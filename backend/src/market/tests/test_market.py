"""ADR 0005: market_price knowledge base (Django side, #188)."""
import io
from datetime import timedelta
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from src.market.clean import clean_market_row
from src.market.models import MarketPrice
from src.market.store import lookup, upsert_rows

TOKEN = "t0ken"


def row(**kw):
    base = {"category": "bikes", "brand": "Honda", "model": "Shine", "year": 2023, "price": 58000,
            "price_type": "used_asking", "city": "Mumbai", "source_url": "https://www.OLX.in/item/shine-1?utm=x#a",
            "title": "Honda Shine 2023 call 9876543210"}
    base.update(kw)
    return base


def no_embed():
    return mock.patch("src.market.store._embed", side_effect=lambda fs: [None] * len(fs))


class CleanTests(TestCase):
    def test_pii_dropped_and_scrubbed(self):
        f = clean_market_row(row(seller_name="Ravi", phone="9876543210", email="r@x.com", photo="a.jpg",
                                 owner_id=7, specs={"storage": "128 GB", "seller": "Ravi", "note": "a@b.co"}),
                             origin="live")
        for k in ("seller_name", "phone", "email", "photo", "owner_id"):
            self.assertNotIn(k, f)
        self.assertNotIn("9876543210", f["title"])
        self.assertEqual(f["specs"], {"storage": "128gb"})
        self.assertEqual(f["source_url"], "https://olx.in/item/shine-1")
        self.assertEqual(f["source_name"], "olx.in")
        self.assertEqual((f["category"], f["brand"], f["model"]), ("Vehicles", "honda", "shine"))

    def test_url_keeps_item_id_params(self):
        a = clean_market_row(row(source_url="https://x.in/view?pid=1&utm_source=g"), origin="live")
        b = clean_market_row(row(source_url="https://x.in/view?pid=2"), origin="live")
        self.assertEqual(a["source_url"], "https://x.in/view?pid=1")
        self.assertNotEqual(a["source_url"], b["source_url"])

    def test_rejects_unusable(self):
        self.assertIsNone(clean_market_row(row(price=100), origin="live"))
        self.assertIsNone(clean_market_row(row(source_url="ftp://x"), origin="live"))
        self.assertIsNone(clean_market_row(row(brand=""), origin="live"))
        self.assertIsNone(clean_market_row(row(price_type="rent"), origin="live"))
        self.assertIsNone(clean_market_row(row(), origin="hacker"))


class StoreTests(TestCase):
    def test_upsert_dedupes_on_url(self):
        with no_embed():
            r1 = upsert_rows([row(), row(source_url="https://olx.in/item/shine-1/")], origin="backfill")
            r2 = upsert_rows([row(price=60000)], origin="live")
        self.assertEqual(r1, {"added": 1, "updated": 0, "dropped": 1})
        self.assertEqual(r2, {"added": 0, "updated": 1, "dropped": 0})
        mp = MarketPrice.objects.get()
        self.assertEqual((mp.price, mp.origin), (60000, "live"))

    def test_lookup_fresh_exact_year_storage(self):
        with no_embed():
            upsert_rows([
                row(source_url="https://a.in/1"),
                row(source_url="https://a.in/2", year=2021),  # year too far
                row(source_url="https://a.in/3", model="Unicorn"),  # other model
                row(source_url="https://a.in/4", observed_at=(timezone.now() - timedelta(days=40)).isoformat()),
                row(source_url="https://b.in/5", year=2024, city="Pune"),
            ], origin="backfill")
        got = [r.source_url for r in lookup(brand="HONDA", model="shine", year=2023, city="pune")]
        self.assertEqual(got, ["https://b.in/5", "https://a.in/1"])
        with no_embed():
            upsert_rows([row(category="phones", brand="Apple", model="iPhone 13", source_url=f"https://c.in/{s}",
                             specs={"storage": s}) for s in ("128GB", "256GB")], origin="backfill")
        self.assertEqual(len(lookup(brand="apple", model="iphone 13", storage="128 GB")), 1)
        self.assertEqual(len(lookup(category="phones", brand="apple", model="iphone 13")), 2)
        self.assertEqual(len(lookup(category="Vehicles", brand="apple", model="iphone 13")), 0)


@override_settings()
class EndpointTests(TestCase):
    def setUp(self):
        self.c = APIClient()
        self.env = mock.patch.dict("os.environ", {"INTERNAL_API_TOKEN": TOKEN})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_token_required(self):
        self.assertEqual(self.c.get("/api/internal/market-prices/?brand=a&model=b").status_code, 403)
        self.assertEqual(self.c.post("/api/internal/market-prices/", {"rows": []}, format="json").status_code, 403)

    def test_post_then_get(self):
        auth = {"HTTP_AUTHORIZATION": f"Bearer {TOKEN}"}
        with no_embed():
            r = self.c.post("/api/internal/market-prices/", {"rows": [row()], "origin": "live"}, format="json", **auth)
        self.assertEqual(r.json(), {"added": 1, "updated": 0, "dropped": 0})
        r = self.c.get("/api/internal/market-prices/?brand=Honda&model=Shine&year=2023", **auth).json()
        self.assertEqual(r["count"], 1)
        src = r["rows"][0]
        self.assertEqual(src["source_name"], "olx.in")
        self.assertEqual(src["observed_at"], timezone.now().date().isoformat())
        self.assertNotIn("embedding", src)
        self.assertTrue(src["age_known"])

    def test_not_in_marketplace_search(self):
        with no_embed():
            upsert_rows([row()], origin="backfill")
        body = self.c.get("/api/listings/?search=shine").json()
        results = body.get("results", body) if isinstance(body, dict) else body
        self.assertEqual(len(results), 0)


class IngestCommandTests(TestCase):
    def run_cmd(self, *args):
        out = io.StringIO()
        call_command("ingest_market_prices", *args, stdout=out, stderr=io.StringIO())
        return out.getvalue()

    def test_needs_category_or_refresh(self):
        with self.assertRaises(CommandError):
            self.run_cmd()

    def test_dry_run_spends_nothing(self):
        with mock.patch("src.market.management.commands.ingest_market_prices.call_ingest") as ci:
            out = self.run_cmd("--category", "bikes", "--dry-run")
        ci.assert_not_called()
        self.assertIn("would search: Vehicles | Honda Shine", out)

    def test_ingest_upserts_and_respects_credit_cap(self):
        calls = []

        def fake(category, brand, model, left):
            calls.append((brand, model, left))
            return [row(brand=brand, model=model, source_url=f"https://x.in/{brand}-{model}".replace(" ", "-"))], 150, {}

        with mock.patch("src.market.management.commands.ingest_market_prices.call_ingest", side_effect=fake), no_embed():
            out = self.run_cmd("--category", "bikes", "--max-credits", "300")
        self.assertEqual(len(calls), 2)  # 150 + 150 = cap
        self.assertEqual(calls[1][2], 150)
        self.assertEqual(MarketPrice.objects.filter(origin="backfill").count(), 2)
        self.assertIn("credit cap 300 reached", out)

    def test_refresh_skips_recent_models(self):
        with no_embed():
            upsert_rows([row()], origin="backfill")  # Honda Shine seen today
        with mock.patch("src.market.management.commands.ingest_market_prices.call_ingest") as ci:
            out = self.run_cmd("--refresh", "--dry-run")
        ci.assert_not_called()
        self.assertNotIn("Honda Shine\n", out)
        self.assertIn("Honda Activa", out)

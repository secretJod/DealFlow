"""ADR 0006 §3 (#200): buyer internal search, step proxy, SavedListing."""
import os
from unittest import mock

import requests
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from src.buyer.models import BuyerSession, SavedListing
from src.listings.models import Listing

TOKEN = "t0ken"


def no_vectors():
    return mock.patch("src.listings.search.vector_ranking", side_effect=RuntimeError("no model in tests"))


class Base(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user("seller", password="x")
        self.buyer = User.objects.create_user("buyer", password="x")
        mk = lambda **kw: Listing.objects.create(owner=kw.pop("owner", self.seller), status=kw.pop("status", "published"), **kw)
        self.shine = mk(title="Honda Shine 2022", category="Vehicles", price=52000, condition="good", location="Mumbai",
                        phone="+919876543210", contact_consent=True)
        self.shine_pune = mk(title="Honda Shine 2021", category="Vehicles", price=45000, condition="fair", location="Pune")
        self.pricey = mk(title="Honda Shine 2024", category="Vehicles", price=90000, condition="new", location="Mumbai")
        self.draft = mk(title="Honda Shine draft", category="Vehicles", price=40000, condition="good", status="draft")
        self.own = mk(title="Honda Shine mine", category="Vehicles", price=41000, condition="good", owner=self.buyer)
        self.c = APIClient()
        env = mock.patch.dict(os.environ, {"INTERNAL_API_TOKEN": TOKEN})
        env.start()
        self.addCleanup(env.stop)
        nv = no_vectors()
        nv.start()
        self.addCleanup(nv.stop)


class SearchTests(Base):
    def get(self, **params):
        return self.c.get("/api/internal/buyer/search", params, HTTP_AUTHORIZATION=f"Bearer {TOKEN}")

    def test_needs_token(self):
        self.assertEqual(self.c.get("/api/internal/buyer/search", {"q": "shine"}).status_code, 401)
        self.assertEqual(self.c.get("/api/internal/buyer/search", {"q": "shine"}, HTTP_AUTHORIZATION="Bearer no").status_code, 401)

    def test_published_only_budget_slack_and_excludes_own(self):
        r = self.get(q="honda shine", budget_max=50000, exclude_owner=self.buyer.id).json()
        ids = {x["listing_id"] for x in r["results"]}
        # 52000 <= 50000*1.1, 45000 ok; 90000 too pricey; draft and own excluded
        self.assertEqual(ids, {self.shine.id, self.shine_pune.id})

    def test_condition_and_city_filters(self):
        r = self.get(q="shine", condition_min="good", city="mumbai").json()
        ids = [x["listing_id"] for x in r["results"]]
        self.assertEqual(set(ids), {self.shine.id, self.pricey.id})
        self.assertTrue(all(x["same_city"] for x in r["results"]))

    def test_no_query_lists_newest_with_filters_and_caps(self):
        r = self.get(category="vehicles", limit=500).json()
        self.assertEqual(r["count"], 4)   # all published (incl. buyer's own when not excluded), no draft
        self.assertNotIn(self.draft.id, [x["listing_id"] for x in r["results"]])

    def test_rows_never_carry_contact(self):
        x = self.get(q="shine").json()["results"][0]
        for k in ("phone", "whatsapp", "owner", "contact_consent"):
            self.assertNotIn(k, x)
        self.assertIn("price", x)

    def test_bad_numbers_400(self):
        self.assertEqual(self.get(budget_max="lots").status_code, 400)


def ai_ok(payload=None):
    resp = mock.Mock(status_code=200)
    resp.raise_for_status = mock.Mock()
    resp.json = mock.Mock(return_value=payload or {"state": {"buyer": {}}, "reply": "What's your budget?",
                                                    "ui": {"type": "buyer_clarify"}, "usage": {}})
    return mock.patch("src.buyer.views.requests.post", return_value=resp)


class StepTests(Base):
    def setUp(self):
        super().setUp()
        self.c.force_authenticate(self.buyer)

    def step(self, event, sid=None):
        body = {"event": event}
        if sid:
            body["session_id"] = sid
        return self.c.post("/api/buyer/step", body, format="json")

    def test_login_required(self):
        self.assertEqual(APIClient().post("/api/buyer/step", {"event": {"type": "start"}}, format="json").status_code, 401)

    def test_first_step_creates_session_and_thread(self):
        with ai_ok() as post:
            r = self.step({"type": "answer", "text": "honda shine under 50k, call 9876543210"})
        self.assertEqual(r.status_code, 200)
        sid = r.json()["session_id"]
        s = BuyerSession.objects.get(pk=sid)
        self.assertEqual(s.owner, self.buyer)
        sent = post.call_args.kwargs["json"]
        self.assertEqual(sent["thread_id"], f"buyer:{sid}")
        self.assertEqual(sent["user_id"], self.buyer.id)
        self.assertNotIn("9876543210", sent["event"]["text"])
        self.assertEqual(sent["state"]["saved_ids"], [])
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], f"Bearer {TOKEN}")

    def test_other_users_session_404(self):
        other = BuyerSession.objects.create(owner=self.seller)
        self.assertEqual(self.step({"type": "answer", "text": "x"}, sid=str(other.pk)).status_code, 404)
        self.assertEqual(self.step({"type": "answer", "text": "x"}, sid="not-a-uuid").status_code, 404)

    def test_bad_event_400(self):
        self.assertEqual(self.step({"type": "hack"}).status_code, 400)

    def test_save_stores_and_returns_saved_ids_and_notice(self):
        with ai_ok():
            r = self.step({"type": "save", "listing_id": self.shine.id}).json()
        self.assertTrue(SavedListing.objects.filter(owner=self.buyer, listing=self.shine).exists())
        self.assertEqual(r["state"]["buyer"]["saved_ids"], [self.shine.id])
        self.assertIn("Saved", r["notice"])
        with ai_ok():   # idempotent
            self.step({"type": "save", "listing_id": self.shine.id})
        self.assertEqual(SavedListing.objects.count(), 1)
        with ai_ok():
            r = self.step({"type": "unsave", "listing_id": self.shine.id}).json()
        self.assertEqual(r["state"]["buyer"]["saved_ids"], [])

    def test_save_rejects_draft_and_own(self):
        self.assertEqual(self.step({"type": "save", "listing_id": self.draft.id}).status_code, 404)
        self.assertEqual(self.step({"type": "save", "listing_id": self.own.id}).status_code, 400)

    def test_contact_never_carries_a_number(self):
        with ai_ok({"state": {"buyer": {}, "phone": "+919876543210"}, "reply": "ok", "ui": {"type": "deals", "deals": []}}):
            r = self.step({"type": "contact", "listing_id": self.shine.id})
        self.assertNotIn("9876543210", r.content.decode())
        self.assertIn("Show number", r.json()["notice"])

    def test_invented_deals_are_dropped(self):
        deals = [{"listing_id": self.shine.id, "title": "real"}, {"listing_id": 99999, "title": "made up"},
                 {"listing_id": self.draft.id, "title": "draft"}]
        with ai_ok({"state": {}, "reply": "deals", "ui": {"type": "deals", "deals": deals}}):
            r = self.step({"type": "answer", "text": "shine"}).json()
        self.assertEqual([d["listing_id"] for d in r["ui"]["deals"]], [self.shine.id])

    def test_ai_down_503_keeps_session(self):
        with mock.patch("src.buyer.views.requests.post", side_effect=requests.ConnectionError()):
            r = self.step({"type": "answer", "text": "x"})
        self.assertEqual(r.status_code, 503)
        self.assertTrue(BuyerSession.objects.filter(pk=r.json()["session_id"]).exists())
        with mock.patch("src.buyer.views.requests.post", side_effect=requests.Timeout()):
            self.assertEqual(self.step({"type": "answer", "text": "x"}).status_code, 504)


class SavedTests(Base):
    def test_list_and_delete(self):
        self.c.force_authenticate(self.buyer)
        SavedListing.objects.create(owner=self.buyer, listing=self.shine)
        SavedListing.objects.create(owner=self.seller, listing=self.pricey)
        r = self.c.get("/api/buyer/saved/").json()
        self.assertEqual([x["listing_id"] for x in r["results"]], [self.shine.id])
        self.assertEqual(self.c.delete(f"/api/buyer/saved/{self.shine.id}/").status_code, 204)
        self.assertEqual(SavedListing.objects.filter(owner=self.buyer).count(), 0)

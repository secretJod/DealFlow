"""Backfill / refresh the market-price knowledge base (ADR 0005 §3).

    python manage.py ingest_market_prices --category bikes [--max-credits 300] [--dry-run]
    python manage.py ingest_market_prices --refresh --max-credits 300   # weekly cron
    python manage.py ingest_market_prices --category phones --models my_list.yaml

For each model it calls the AI service ``POST /internal/market/ingest`` (which runs
plan_queries → web_research → extract_prices through Tavily search+extract; no
raw scraping) and upserts the returned rows here. Tavily spend is counted in the
shared SEARCH_MONTHLY_LIMIT counter by the AI service, and capped per run by
--max-credits. ``--refresh`` covers every category but only models whose newest
row is older than 21 days. Rows older than 365 days are purged at the end.
"""
import os
import time
from pathlib import Path

import requests
import yaml
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from src.market.store import newest_observed, purge_old, upsert_rows

SEED_FILE = Path(__file__).resolve().parents[2] / "seed_models.yaml"
REFRESH_AFTER_DAYS = 21
INGEST_TIMEOUT = 90


def ai_ingest_url():
    base = os.getenv("FLASK_AI_URL", "http://127.0.0.1:5001").rstrip("/")
    for suffix in ("/v2/chat", "/chat"):
        if base.endswith(suffix):
            base = base[: -len(suffix)]
    return f"{base}/internal/market/ingest"


def load_seed(path):
    data = yaml.safe_load(Path(path).read_text()) or {}
    if not isinstance(data, dict):
        raise CommandError(f"{path}: expected a mapping of categories")
    return data


def call_ingest(category, brand, model, max_credits):
    headers = {}
    if os.getenv("INTERNAL_API_TOKEN"):
        headers["Authorization"] = f"Bearer {os.getenv('INTERNAL_API_TOKEN')}"
    resp = requests.post(ai_ingest_url(), timeout=INGEST_TIMEOUT, headers=headers, json={
        "category": category, "models": [{"brand": brand, "model": model}], "max_credits": max_credits})
    resp.raise_for_status()
    body = resp.json()
    return body.get("rows") or [], int(body.get("usage", {}).get("tavily_credits") or 0), body


class Command(BaseCommand):
    help = "Fill market_price from public pages via the AI service (Tavily search+extract)."

    def add_arguments(self, parser):
        parser.add_argument("--category", help="bikes|cars|phones|laptops|tvs|furniture")
        parser.add_argument("--models", help="YAML file in the seed_models.yaml format")
        parser.add_argument("--refresh", action="store_true",
                            help=f"all categories, only models with no row newer than {REFRESH_AFTER_DAYS} days")
        parser.add_argument("--max-credits", type=int, default=300)
        parser.add_argument("--dry-run", action="store_true", help="list what would be searched; spend nothing")

    def handle(self, *args, **o):
        if not o["refresh"] and not o["category"]:
            raise CommandError("pass --category <name> or --refresh")
        if o["max_credits"] < 1:
            raise CommandError("--max-credits must be >= 1")
        seed = load_seed(o["models"] or SEED_FILE)
        keys = list(seed) if o["refresh"] and not o["category"] else [o["category"]]
        for k in keys:
            if k not in seed:
                raise CommandError(f"unknown category {k!r}; known: {', '.join(seed)}")

        cutoff = timezone.now() - timezone.timedelta(days=REFRESH_AFTER_DAYS)
        todo = []
        for k in keys:
            for brand, model in seed[k].get("models") or []:
                last = newest_observed(brand, model)
                if o["refresh"] and last and last > cutoff:
                    continue
                todo.append((seed[k].get("category") or k, brand, model))

        if o["dry_run"]:
            for c, b, m in todo:
                self.stdout.write(f"would search: {c} | {b} {m}")
            self.stdout.write(f"dry run: {len(todo)} models, nothing spent")
            return

        started, credits, totals, errors = time.monotonic(), 0, {"added": 0, "updated": 0, "dropped": 0}, 0
        for c, b, m in todo:
            left = o["max_credits"] - credits
            if left <= 0:
                self.stdout.write(f"credit cap {o['max_credits']} reached; stopping")
                break
            try:
                rows, spent, body = call_ingest(c, b, m, left)
            except (requests.RequestException, ValueError) as exc:
                errors += 1
                self.stderr.write(f"{b} {m}: ingest failed ({exc.__class__.__name__})")
                continue
            credits += spent
            res = upsert_rows(rows, origin="backfill")
            for key in totals:
                totals[key] += res[key]
            self.stdout.write(f"{b} {m}: +{res['added']} ~{res['updated']} -{res['dropped']} ({spent} credits)")
            if body.get("budget_exhausted"):
                self.stdout.write("monthly search budget exhausted; stopping")
                break
        purged = purge_old()
        self.stdout.write(self.style.SUCCESS(
            f"done: added {totals['added']}, updated {totals['updated']}, dropped {totals['dropped']}, "
            f"purged {purged}, errors {errors}, credits {credits}, {time.monotonic() - started:.1f}s"))

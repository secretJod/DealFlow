"""Market-price knowledge base client and routing rules (ADR 0005 §4).

Django owns the table and every write (``clean_market_row``); the AI service only
calls the internal endpoints:
  GET  {DJANGO_URL}/api/internal/market-prices/   fresh exact matches
  POST {DJANGO_URL}/api/internal/market-prices/   write back live web prices (origin=live)
"""
from __future__ import annotations

import datetime
import logging
import os
import threading

import requests

log = logging.getLogger("seller.market")

KB_MIN_MATCHES = int(os.getenv("KB_MIN_MATCHES", "5"))
KB_MIN_SOURCES = 2
KB_MIN_LOCAL = 2
LOOKUP_TIMEOUT = 3.0
WRITE_TIMEOUT = 5.0


def _base():
    return os.getenv("DJANGO_URL", "http://127.0.0.1:8000").rstrip("/") + "/api/internal/market-prices/"


def _headers():
    t = os.getenv("INTERNAL_API_TOKEN")
    return {"Authorization": f"Bearer {t}"} if t else {}


def lookup(u: dict, http=requests.get) -> list[dict]:
    """Fresh exact brand+model rows for the seller's item ([] on any error: the web path takes over)."""
    if not (u.get("brand") and u.get("model")):
        return []
    params = {k: u.get(k) for k in ("category", "brand", "model", "year", "age_months", "storage", "city")
              if u.get(k) not in (None, "")}
    try:
        r = http(_base(), params=params, headers=_headers(), timeout=LOOKUP_TIMEOUT)
        r.raise_for_status()
        rows = r.json().get("rows") or []
        return [x for x in rows if isinstance(x, dict)]
    except Exception as exc:  # noqa: BLE001
        log.warning("kb lookup failed: %s", type(exc).__name__)
        return []


def to_points(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """KB rows -> (used points, new points) in the extract_prices point shape plus provenance."""
    used, new = [], []
    for x in rows:
        try:
            price = int(x["price"])
        except (KeyError, TypeError, ValueError):
            continue
        p = {"price": price, "url": x.get("url"), "title": (x.get("title") or "")[:120], "year": x.get("year"),
             "km": x.get("km"), "condition": x.get("condition"), "source_name": x.get("source_name"),
             "observed_at": x.get("observed_at"), "city": x.get("city"), "state": x.get("state"),
             "age_known": bool(x.get("age_known", x.get("year") is not None or x.get("age_months") is not None))}
        if x.get("price_type") == "new":
            new.append({**p, "kind": "market_new"})
        else:
            used.append({**p, "kind": "market_used"})
    return used, new


def enough(used: list[dict], u: dict) -> bool:
    """ADR 0005 §4: ≥ KB_MIN_MATCHES age-known used rows, from ≥ 2 sources, ≥ 2 in the seller's city/state.

    The locality rule applies only when the seller's city is known (we never guess it)."""
    rows = [p for p in used if p.get("age_known")]
    if len(rows) < KB_MIN_MATCHES or len({p.get("source_name") for p in rows}) < KB_MIN_SOURCES:
        return False
    city = (u.get("city") or "").strip().lower()
    if not city:
        return True
    local = [p for p in rows if city in ((p.get("city") or "").lower(), (p.get("state") or "").lower())]
    return len(local) >= KB_MIN_LOCAL


def rows_for_writeback(points: list[dict], u: dict) -> list[dict]:
    """Verified web prices (already literal-on-page + outlier-filtered) -> market_price rows. No PII."""
    out = []
    for p in points:
        if not str(p.get("url") or "").startswith("http"):
            continue
        out.append({"category": u.get("category"), "brand": u.get("brand"), "model": u.get("model"),
                    "variant": u.get("variant"), "storage": u.get("storage"), "year": p.get("year"),
                    "km": p.get("km"), "condition": p.get("condition"), "price": p["price"],
                    "price_type": "new" if p.get("kind") in ("new", "web_new") else "used_asking",
                    "source_url": p["url"], "title": p.get("title"), "city": u.get("city") if p.get("local") else None,
                    "observed_at": datetime.datetime.now(datetime.timezone.utc).isoformat()})
    return out


def write_back(rows: list[dict], http=requests.post, background=True) -> None:
    """Fire-and-forget POST so the seller never waits on it (flywheel, ADR 0005 §3)."""
    if not rows:
        return

    def send():
        try:
            http(_base(), json={"rows": rows[:200], "origin": "live"}, headers=_headers(),
                 timeout=WRITE_TIMEOUT).raise_for_status()
        except Exception as exc:  # noqa: BLE001
            log.warning("kb write-back failed: %s", type(exc).__name__)

    if background:
        threading.Thread(target=send, daemon=True).start()
    else:
        send()

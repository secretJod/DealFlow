"""Buyer tools: listing_search (Django internal endpoint) and pricing (market_price KB, ADR 0005)."""
from __future__ import annotations

import datetime as dt
import logging
import os
import statistics

import requests

from seller import market

from tracing import traceable  # noqa: E402  (#234, no-op without a LangSmith key)

log = logging.getLogger("buyer.tools")
SEARCH_TIMEOUT = float(os.getenv("BUYER_SEARCH_TIMEOUT_SECONDS", "3"))
MIN_BUYABLE = 3


def _headers():
    token = os.getenv("INTERNAL_API_TOKEN")
    return {"Authorization": f"Bearer {token}"} if token else {}


def query_text(slots: dict) -> str:
    parts = [slots.get("brand"), slots.get("model"), *(slots.get("must_haves") or [])]
    q = " ".join(p for p in parts if p)
    return q or (slots.get("category") or "")


@traceable("buyer.listing_search")
def listing_search(slots: dict, user_id=None, http=requests.get) -> list[dict]:
    """Published listings matching the slots ([] on error). The buyer's own listings are excluded."""
    params = {"q": query_text(slots), "category": slots.get("category"), "budget_min": slots.get("budget_min"),
              "budget_max": slots.get("budget_max"), "condition_min": slots.get("condition_min"),
              "city": slots.get("city"), "exclude_owner": user_id, "limit": 30}
    params = {k: v for k, v in params.items() if v not in (None, "")}
    url = os.getenv("DJANGO_URL", "http://127.0.0.1:8000").rstrip("/") + "/api/internal/buyer/search"
    try:
        r = http(url, params=params, headers=_headers(), timeout=SEARCH_TIMEOUT)
        r.raise_for_status()
        rows = r.json().get("results") or []
        return [x for x in rows if isinstance(x, dict) and isinstance(x.get("listing_id"), int)]
    except Exception as exc:  # noqa: BLE001
        log.warning("buyer listing_search failed: %s", type(exc).__name__)
        return []


@traceable("buyer.kb_rows")
def kb_rows(slots: dict, kb=market.lookup) -> list[dict]:
    if not (slots.get("brand") and slots.get("model")):
        return []
    u = {"category": slots.get("category"), "brand": slots.get("brand"), "model": slots.get("model"),
         "city": slots.get("city")}
    storage = next((m for m in slots.get("must_haves") or [] if m.upper().endswith("GB")), None)
    if storage:
        u["storage"] = storage
    return kb(u) or []


def estimates(candidates: list[dict], rows: list[dict], now: dt.date | None = None) -> dict:
    """listing_id -> median KB used price for that candidate's age (±12 months), else the overall median."""
    used, _new = market.to_points(rows)
    if not used:
        return {c["listing_id"]: None for c in candidates}
    year_now = (now or dt.date.today()).year
    overall = int(statistics.median(p["price"] for p in used))
    out = {}
    for c in candidates:
        est = overall
        if c.get("age_months") is not None:
            yr = year_now - round(c["age_months"] / 12)
            near = [p["price"] for p in used if p.get("year") and abs(p["year"] - yr) <= 1]
            if len(near) >= 2:
                est = int(statistics.median(near))
        out[c["listing_id"]] = est
    return out


def market_refs(rows: list[dict], limit: int = 5) -> list[dict]:
    """KB rows shown as "Market reference: not for sale here" (never buyable, no contact/save)."""
    used, new = market.to_points(rows)
    refs = [{"title": p["title"], "price": p["price"], "source_name": p.get("source_name"), "url": p.get("url"),
             "observed_at": p.get("observed_at"), "kind": p["kind"]} for p in used + new]
    return refs[:limit]


def _u(slots: dict) -> dict:
    u = {k: slots.get(k) for k in ("category", "brand", "model", "city")}
    storage = next((m for m in slots.get("must_haves") or [] if m.upper().endswith("GB")), None)
    if storage:
        u["storage"] = storage
    return u


def web_key(slots: dict) -> str:
    u = _u(slots)
    return "|".join(str(u.get(k) or "").lower() for k in ("category", "brand", "model", "storage", "city"))


@traceable("buyer.web_refs")
def web_refs(slots: dict, *, fetch=None, extract=None, store=market.write_back, llm_json=None) -> tuple[list[dict], dict]:
    """ADR 0006 §3 (#210): at most ONE Tavily search for a market reference when the KB has nothing.

    Needs brand + model (no vague searches). Credits go through Django's monthly budget (fetch_pages).
    Prices found are written back to the KB (origin live), so the next buyer hits the KB instead.
    Returns (refs, usage).
    """
    u = _u(slots)
    if not (u.get("brand") and u.get("model")):
        return [], {"skipped": "no brand+model"}
    from seller import web
    from seller.agent import extract as AE
    from seller.agent.plan import template_queries
    fetch = fetch or web.fetch_pages
    extract = extract or AE.extract_prices
    query = template_queries(u, 1)[0][0]
    try:
        res = fetch([query])
        used, new, ex_usage = extract(res.pages, u, llm_json)
    except Exception as exc:  # noqa: BLE001  never break the buyer turn
        log.warning("buyer web reference failed: %s", type(exc).__name__)
        return [], {"errors": [type(exc).__name__]}
    usage = {"tavily_credits": (res.usage or {}).get("tavily_credits", 0), "query": query,
             "missing": list(res.missing or []), "extract": ex_usage}
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    points = [{**p, "kind": "web_used"} for p in used] + [{**p, "kind": "web_new"} for p in new]
    if points and store:
        try:
            store(market.rows_for_writeback(points, u))
        except Exception as exc:  # noqa: BLE001
            log.warning("buyer web write-back failed: %s", type(exc).__name__)
    from urllib.parse import urlparse
    refs = [{"title": (p.get("title") or "")[:120], "price": p["price"],
             "source_name": urlparse(p.get("url") or "").netloc.removeprefix("www.") or None,
             "url": p.get("url"), "observed_at": now, "kind": p["kind"]} for p in points]
    return refs[:5], usage

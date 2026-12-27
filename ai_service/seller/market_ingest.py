"""POST /internal/market/ingest: backfill rows for Django's ingest_market_prices (ADR 0005 §3).

Reuses plan_queries → web_research (Tavily search+extract, shared monthly budget) →
extract_prices. No seller, no graph thread, no raw scraping. Django validates
(clean_market_row), embeds and upserts the returned rows.
"""
import hmac
import os
import time

from flask import Blueprint, jsonify, request

from . import market as MK
from . import web
from .agent import extract as AE
from .agent import plan as AP

bp = Blueprint("market_ingest", __name__)

CREDITS_PER_QUERY = web.search_credits() + 1   # advanced search + its share of /extract


def _llm():
    if not os.getenv("GROQ_API_KEY"):
        return None
    from .agent.llm import groq_json
    return groq_json


def ingest_model(category, brand, model, max_credits, *, fetch=None, llm_json=None):
    fetch = fetch or web.fetch_pages
    u = {"category": category, "brand": brand, "model": model}
    n = min(web.MAX_QUERIES, max_credits // CREDITS_PER_QUERY)
    if n < 1:
        return [], {"tavily_credits": 0, "skipped": "max_credits too low"}, False
    queries, domains, _ = AP.plan(u, 1, None, llm_json)
    res = fetch(queries[:n], domains)
    used, new, _ = AE.extract_prices(res.pages, u, llm_json)
    rows = MK.rows_for_writeback(used + new, u)
    exhausted = web.BUDGET_EXHAUSTED in (res.missing or [])
    return rows, {"tavily_credits": res.usage.get("tavily_credits", 0), "queries": queries[:n]}, exhausted


@bp.route("/internal/market/ingest", methods=["POST"])
def market_ingest():
    token = os.getenv("INTERNAL_API_TOKEN")
    if not token or not hmac.compare_digest(request.headers.get("Authorization", ""), f"Bearer {token}"):
        return jsonify({"error": {"code": "unauthorized", "message": "invalid internal token"}}), 401
    body = request.get_json(silent=True) or {}
    category, models = body.get("category"), body.get("models")
    try:
        left = max(0, int(body.get("max_credits", 0)))
    except (TypeError, ValueError):
        left = 0
    if not isinstance(category, str) or not isinstance(models, list) or not models:
        return jsonify({"error": {"code": "bad_request", "message": "category and models[] required"}}), 400
    start, rows, credits, exhausted = time.monotonic(), [], 0, False
    llm_json = _llm()
    for m in models[:10]:
        if not isinstance(m, dict) or not m.get("brand") or not m.get("model") or exhausted:
            continue
        got, usage, exhausted = ingest_model(category, str(m["brand"])[:80], str(m["model"])[:80],
                                             left - credits, llm_json=llm_json)
        rows += got
        credits += usage.get("tavily_credits", 0)
    return jsonify({"rows": rows, "budget_exhausted": exhausted,
                    "usage": {"tavily_credits": credits, "ms": int((time.monotonic() - start) * 1000)}})

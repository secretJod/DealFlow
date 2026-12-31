"""extract_prices: concrete prices from crawled pages (ADR 0003 §8.3.5).

* LLM per page (parallel); a price is accepted ONLY if that amount literally appears in the page text
  (any Indian rendering: 62,000 / 62000 / 62k / 0.62 lakh, via research.parse_inr) - anti-hallucination.
* Regex fallback when the LLM fails, using the text around each amount to tell used from new.
* kind="new" (ex-showroom / on-road / MRP / launch) is kept apart: depreciation reference only.
* Prices for other models (by research.is_match on the surrounding text / title) are dropped.
"""
from __future__ import annotations

import re
import statistics
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from .. import research as R
from .understand import title_of

from tracing import traceable  # noqa: E402  (#234, no-op without a LangSmith key)

NEW_WORDS = re.compile(r"ex[- ]?showroom|on[- ]?road|\bmrp\b|launch(?:ed)? (?:at|price)|new price|price of new|"
                       r"starts? (?:at|from)|starting (?:at|from|price)|brand new", re.I)
USED_WORDS = re.compile(r"used|second[- ]?hand|resale|pre[- ]?owned|refurb|selling|olx|km|owner|old", re.I)
PAGE_CHARS = 6000
# Category / listing-index / home pages ("289155 Used Cars in India - OLX", "Used Cars With Search Options |
# CarDekho", a site root): they list many different items, so any price on them is not a comparable.
INDEX_TITLE_RE = re.compile(r"^\s*[\d,]{3,}\+?\s+(?:used|second|pre)|search options|\bfor sale in india\b|"
                            r"^\s*used (?:cars|bikes|mobiles|phones)\b(?! for)|buy (?:&|and) sell used|"
                            r"\bnew & used\b|\bhome\s*(?:page)?\s*[|-]", re.I)


def is_index_page(page: dict) -> bool:
    from urllib.parse import urlparse
    path = urlparse(page.get("url") or "").path.strip("/")
    if not path:
        return True
    return bool(INDEX_TITLE_RE.search(page.get("title") or ""))


def mentions_model(page: dict, u: dict) -> bool:
    model = str(u.get("model") or "").strip().lower()
    if not model:
        return False
    hay = f"{page.get('title', '')} {page.get('url', '')} {(page.get('content') or '')[:PAGE_CHARS]}".lower()
    toks = [t for t in re.split(r"[\s\-_/]+", model) if t]
    return all(t in hay or t.replace(" ", "-") in hay for t in toks)


CAR_SITE_RE = re.compile(r"cardekho|carwale|cars24|spinny|\bused[- ]cars?\b|/cars?[_/-]", re.I)
BIKE_SITE_RE = re.compile(r"bikedekho|bikewale|\bused[- ](?:bikes?|scooters?)\b|/(?:bikes?|motorcycles?|scooters?)[_/-]",
                          re.I)


def subtype_mismatch(page: dict, u: dict) -> bool:
    vt = u.get("item_type") if u.get("category") == "Vehicles" else None
    hay = f"{page.get('url', '')} {page.get('title', '')}"
    if vt in ("bike", "scooter"):
        return bool(CAR_SITE_RE.search(hay))
    if vt == "car":
        return bool(BIKE_SITE_RE.search(hay))
    return False


def comparable_pages(pages: list[dict], u: dict) -> list[dict]:
    """Drop index/home pages, other vehicle sub-types, and pages that never mention the model (P0 2026-12-29)."""
    return [p for p in pages if not is_index_page(p) and not subtype_mismatch(p, u) and mentions_model(p, u)]


def amounts_in(text: str) -> set[int]:
    return set(R.parse_inr(text or ""))


def _spec(u: dict) -> dict:
    return R.match_spec({"title": title_of(u), "brand": u.get("brand"), "variant": u.get("storage") or u.get("variant")})


def regex_prices(page: dict, u: dict) -> list[dict]:
    text = page.get("content") or ""
    spec = _spec(u)
    page_matches = R.is_match(page.get("title", "") + " " + text[:400], spec)
    out = []
    for m in R.PRICE_RE.finditer(text):
        window = text[max(0, m.start() - 160): m.end() + 60]
        vals = R.parse_inr(m.group(0) + text[m.end(): m.end() + 30])
        if not vals:
            continue
        if not (page_matches or R.is_match(window, spec)):
            continue
        before = text[max(0, m.start() - 100): m.start()]
        kind = "new" if NEW_WORDS.search(before) and not USED_WORDS.search(before[-40:]) else "used"
        yr = re.search(r"\b(20[0-2]\d)\b", window)
        out.append({"price": vals[0], "kind": kind, "url": page["url"], "title": page.get("title", "")[:120],
                    "year": int(yr.group(1)) if yr else None, "km": None, "condition": None})
    return out


def _llm_prices(page: dict, u: dict, llm_json: Callable) -> list[dict]:
    item = {k: v for k, v in u.items() if k in ("brand", "model", "variant", "storage", "year", "category")}
    data, _ = llm_json("extract_prices", {"item": item, "title": page.get("title", "")[:200],
                                          "content": (page.get("content") or "")[:PAGE_CHARS]})
    present = amounts_in(page.get("content") or "")
    out = []
    for p in data.get("prices") or []:
        try:
            price = int(float(p.get("price")))
        except (TypeError, ValueError, AttributeError):
            continue
        if price not in present:            # not literally on the page -> hallucinated, drop
            continue
        kind = "new" if str(p.get("kind", "")).lower() == "new" else "used"
        out.append({"price": price, "kind": kind, "url": page["url"], "title": (p.get("title") or page.get("title", ""))[:120],
                    "year": p.get("year") if isinstance(p.get("year"), int) else None,
                    "km": p.get("km") if isinstance(p.get("km"), int) else None,
                    "condition": p.get("condition") if isinstance(p.get("condition"), str) else None})
    return out


def remove_outliers(points: list[dict]) -> list[dict]:
    """1.5xIQR with >=4 points, else keep 0.4x-2.5x of the median."""
    if len(points) < 2:
        return points
    vals = sorted(p["price"] for p in points)
    if len(vals) >= 4:
        q1, _, q3 = statistics.quantiles(vals, n=4, method="inclusive")
        lo, hi = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
    else:
        med = statistics.median(vals)
        lo, hi = 0.4 * med, 2.5 * med
    return [p for p in points if lo <= p["price"] <= hi]


@traceable("seller.extract_prices")
def extract_prices(pages: list[dict], u: dict, llm_json: Callable | None = None,
                   max_workers: int = 6) -> tuple[list[dict], list[dict], dict]:
    """Return (used prices without outliers, new prices, usage)."""
    usage = {"llm_pages": 0, "fallback_pages": 0}

    def one(page):
        """Return (prices, source). Regex fallback when the LLM raises OR finds nothing on the page."""
        if llm_json is not None:
            try:
                got = _llm_prices(page, u, llm_json)
                if got:
                    return got, "llm"
            except Exception:
                pass
        return regex_prices(page, u), "fallback"

    pages = [p for p in pages if p.get("content")]
    before = len(pages)
    pages = comparable_pages(pages, u)
    usage["dropped_mismatch"] = before - len(pages)   # ADR 0003 §10.6
    with ThreadPoolExecutor(max_workers=max(1, min(max_workers, len(pages) or 1))) as pool:
        results = list(pool.map(one, pages))
    usage["llm_pages"] = sum(1 for _, src in results if src == "llm")      # counted after the pool (no races)
    usage["fallback_pages"] = sum(1 for _, src in results if src == "fallback")
    found = [x for batch, _ in results for x in batch]
    lo, hi = R.MIN_PRICE, R.MAX_PRICE
    found = [p for p in found if lo <= p["price"] <= hi]
    used = [p for p in found if p["kind"] == "used"]
    new = [p for p in found if p["kind"] == "new"]
    # one page can't dominate: at most 3 used prices per URL (closest to the page median)
    by_url: dict[str, list[dict]] = {}
    for p in used:
        by_url.setdefault(p["url"], []).append(p)
    capped = []
    for pts in by_url.values():
        med = statistics.median(p["price"] for p in pts)
        capped += sorted(pts, key=lambda p: abs(p["price"] - med))[:3]
    kept = remove_outliers(capped)
    usage.update({"used_found": len(capped), "used_kept": len(kept), "new_found": len(new)})
    return kept, new, usage

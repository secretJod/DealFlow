"""combine: deterministic price estimate (ADR 0003 §8.3.6). No LLM: every number comes from here.

Inputs: used web prices (already outlier-filtered), new prices (depreciation reference only), and
PUBLISHED exact-match DealFlow listings. Each point is adjusted to the seller's item (age, condition,
km), then P25/median/P75 give low/suggested/high.
"""
from __future__ import annotations

import datetime
import re
import statistics
from urllib.parse import urlparse

from .. import research as R
from .extract import NEW_WORDS, remove_outliers
from .understand import summary, title_of

from tracing import traceable  # noqa: E402  (#234, no-op without a LangSmith key)

# Condition multipliers (ADR §8.3.6); comparables with no stated condition are assumed "good".
COND = {"new": 1.08, "like_new": 1.0, "good": 0.92, "fair": 0.82, "poor": 0.6}
# Yearly depreciation by category (used for age differences and the new-price reference).
DEPRECIATION = {"Vehicles": 0.10, "Mobiles": 0.18, "Electronics": 0.15, "Furniture": 0.12}
DEFAULT_DEPRECIATION = 0.12
KM_STEP, KM_PCT = 10_000, 0.03          # vehicles: 3% per 10,000 km difference vs a typical example
TYPICAL_KM_PER_YEAR = 8_000
FIRST_YEAR_DROP = {"Vehicles": 0.15, "Mobiles": 0.25, "Electronics": 0.2, "Furniture": 0.3}


def _rate(u):
    return DEPRECIATION.get(u.get("category") or "", DEFAULT_DEPRECIATION)


def _age_years(u) -> float | None:
    if u.get("age_months") is not None:
        return int(u["age_months"]) / 12
    if u.get("year"):
        return max(0, datetime.date.today().year - int(u["year"]))
    return None


def _domain(url: str) -> str:
    return urlparse(url).netloc.removeprefix("www.") if url.startswith("http") else url.split(":")[0]


def adjust(point: dict, u: dict) -> tuple[int, list[str]]:
    """Scale one comparable to the seller's item. Returns (price, notes)."""
    price, notes = float(point["price"]), []
    seller_c = u.get("condition") or "good"
    comp_c = (point.get("condition") or "good").lower().replace(" ", "_")
    if comp_c not in COND:
        comp_c = "good"
    price *= COND[seller_c] / COND[comp_c]
    age = _age_years(u)
    if age is not None and point.get("year"):
        comp_age = max(0, datetime.date.today().year - int(point["year"]))
        price *= (1 - _rate(u)) ** (age - comp_age)
    if u.get("category") == "Vehicles" and u.get("km") and point.get("km"):
        price *= 1 - KM_PCT * ((int(u["km"]) - int(point["km"])) / KM_STEP)
    return int(price), notes


def depreciated_new(new_prices: list[dict], u: dict) -> int | None:
    if not new_prices:
        return None
    base = statistics.median(p["price"] for p in new_prices)
    age = _age_years(u) or 1
    drop = FIRST_YEAR_DROP.get(u.get("category") or "", 0.2)
    value = base * (1 - drop) * (1 - _rate(u)) ** max(0, age - 1) * COND[u.get("condition") or "good"] / COND["like_new"]
    return int(value)


def listing_points(listings: list[R.PricePoint], u: dict) -> list[dict]:
    """Published exact matches only: same model family, and same storage when the item states one."""
    spec = R.match_spec({"title": title_of(u), "brand": u.get("brand"), "variant": u.get("storage") or u.get("variant"),
                         "category": u.get("category")})
    out = []
    for p in listings:
        if not R.is_match(p.title, spec, p.category):
            continue
        toks = set(R._tokens(p.title))
        if spec["storage"] and not (spec["storage"] & {t for t in toks if R._STORAGE.match(t)}):
            continue
        out.append({"price": p.price, "kind": "listing", "url": p.source, "title": p.title, "year": None,
                    "km": None, "condition": None})
    return out


def source_of(p: dict) -> dict:
    """ADR 0003 §9.1 source: {url, title, price, kind, source_name, observed_at, city?}."""
    kind = p.get("ref_kind") if p["kind"] == "new_reference" else p["kind"]
    out = {"url": p["url"], "title": (p.get("title") or "")[:120], "price": p.get("raw", p["price"]), "kind": kind,
           "source_name": "DealFlow" if kind == "listing" else (p.get("source_name") or _domain(p["url"])),
           "observed_at": p.get("observed_at") or datetime.date.today().isoformat()}
    if p.get("city"):
        out["city"] = p["city"]
    return out


_USED_HINT = re.compile(r"\bused\b|second[- ]?hand|pre[- ]?owned|resale", re.I)
# A wide range is not a confident range (P0 2026-12-29: ₹28k-₹94k was shown as "high").
SPREAD_MEDIUM, SPREAD_LOW = 1.6, 2.0
MIN_COMPARABLES = 3          # fewer real used prices -> ask for detail, no suggested price
MAX_GUESS_SPREAD = 1.5       # low confidence + high/low above this -> no single suggested price


def is_new_price_page(p: dict) -> bool:
    """True when a "used" web point really is a new-price page (on-road / ex-showroom / MRP): ADR 0003 §8."""
    text = f"{p.get('title') or ''} {p.get('url') or ''}"
    return bool(NEW_WORDS.search(text)) and not _USED_HINT.search(text)


def split_new(used: list[dict], new: list[dict]) -> tuple[list[dict], list[dict]]:
    """Move web "used" points from new-price pages into the new set (depreciation reference only)."""
    keep, moved = [], []
    for p in used:
        (moved if p.get("kind") not in ("market_used", "listing") and is_new_price_page(p) else keep).append(p)
    return keep, new + [{**p, "kind": "new"} for p in moved]


def cap_confidence(confidence: str, low: float, high: float) -> str:
    spread = high / low if low else float("inf")
    if spread > SPREAD_LOW:
        return "low"
    if spread > SPREAD_MEDIUM and confidence == "high":
        return "medium"
    return confidence


def _r(x: float) -> int:
    step = 500 if x >= 20_000 else 100
    return int(round(x / step) * step)


@traceable("seller.combine")
def combine(used: list[dict], new: list[dict], listings: list[dict], u: dict,
            web_missing: list[str] | None = None) -> dict:
    used, new = split_new(used, new)
    used = [{**p, "kind": "market_used" if p.get("kind") == "market_used" else "web_used"} for p in used]
    new = [{**p, "kind": "market_new" if p.get("kind") == "market_new" else "web_new"} for p in new]
    points = []
    for p in used + listings:
        adj, _ = adjust(p, u)
        points.append({**p, "adjusted": adj})
    points = remove_outliers([{**p, "price": p["adjusted"], "raw": p["price"]} for p in points])
    dep = depreciated_new(new, u)
    reasons, missing = [], list(web_missing or [])
    ref_used = False
    if len(points) < 3 and dep:
        points.append({"price": dep, "raw": int(statistics.median(p["price"] for p in new)), "kind": "new_reference",
                       "ref_kind": new[0]["kind"], "url": new[0]["url"], "title": new[0]["title"],
                       "source_name": new[0].get("source_name"), "observed_at": new[0].get("observed_at")})
        ref_used = True
    if not points:
        if not missing:
            name = title_of(u) or "this item"
            yr = f" ({u['year']})" if u.get("year") else ""
            missing.append(f"no used or new prices for {name}{yr} were found on the web or on DealFlow")
        if not u.get("model"):
            missing.append("the exact model would make the search much more precise")
        return {"suggested": None, "low": None, "high": None, "n": 0, "confidence": "none", "reasons": [],
                "sources": [], "missing": missing}
    vals = sorted(p["price"] for p in points)
    if len(vals) >= 2:
        q1, med, q3 = statistics.quantiles(vals, n=4, method="inclusive")
    else:
        q1 = med = q3 = vals[0]
        q1, q3 = med * 0.92, med * 1.08
    domains = {_domain(p["url"]) for p in points}
    n_real = len([p for p in points if p["kind"] != "new_reference"])
    confidence = "high" if n_real >= 5 and len(domains) >= 2 else "medium" if n_real >= 3 else "low"
    confidence = cap_confidence(confidence, min(q1, med), max(q3, med))

    # reasons (3-5 bullets) that reference the seller's details
    web_n = len([p for p in points if p["kind"] == "web_used"])
    kb_n = len([p for p in points if p["kind"] == "market_used"])
    lst_n = len([p for p in points if p["kind"] == "listing"])
    src = ", ".join(filter(None, [f"{kb_n} recent price{'s' if kb_n != 1 else ''} from our market data" if kb_n else "",
                                     f"{web_n} used listing{'s' if web_n != 1 else ''} on the web" if web_n else "",
                                     f"{lst_n} similar ad{'s' if lst_n != 1 else ''} on DealFlow" if lst_n else ""]))
    if src:
        reasons.append(f"Based on {src} for {title_of(u) or 'similar items'}.")
    cond = u.get("condition") or "good"
    pct = round((1 - COND[cond] / COND["like_new"]) * 100)
    if u.get("defects") or cond != "like_new":
        what = ", ".join(u.get("defects") or []) or cond.replace("_", " ") + " condition"
        reasons.append(f"{what.capitalize()} → about {pct}% below a like-new example." if pct > 0
                       else f"{what.capitalize()}: priced like a clean example.")
    age = _age_years(u)
    if age is not None:
        reasons.append(f"{round(age, 1):g} year{'s' if age != 1 else ''} old: older/newer comparables were adjusted "
                       f"by about {round(_rate(u) * 100)}% per year.")
    if u.get("km") and u.get("category") == "Vehicles":
        typical = int((age or 1) * TYPICAL_KM_PER_YEAR)
        side = "below" if u["km"] < typical else "above"
        reasons.append(f"{u['km']:,} km is {side} the typical {typical:,} km for its age.")
    if ref_used:
        reasons.append(f"Few used prices found, so the new price (₹{int(statistics.median(p['price'] for p in new)):,}) "
                       f"minus typical depreciation was used as a reference.")
    if u.get("city"):
        reasons.append(f"Prices are for {u['city']}; no city adjustment applied.")
    if n_real < 3:
        missing.append(f"only {n_real} used price{'s' if n_real != 1 else ''} found for {summary(u)}")
    seen, sources = set(), []
    for p in sorted(points, key=lambda p: (p["kind"] == "listing", abs(p["price"] - med))):
        if p["url"] in seen:
            continue
        seen.add(p["url"])
        sources.append(source_of(p))
        if len(sources) == 5:
            break
    low, high = _r(min(q1, med)), _r(max(q3, med))
    suggested = _r(med)
    # P0 2026-12-29 (car priced with no model): never guess from too few comparables or a very wide range
    if n_real < MIN_COMPARABLES:
        suggested = None
        missing.append("tell me the exact model, year and km (or variant) so I can find real comparables")
    elif confidence == "low" and low and high / low > MAX_GUESS_SPREAD:
        suggested = None
        missing.append(f"prices found vary too much (₹{low:,}–₹{high:,}) to pick one; "
                       f"the exact variant and year would narrow it")
    return {"suggested": suggested, "low": low, "high": high, "n": len(points),
            "confidence": confidence, "reasons": reasons[:5], "sources": sources, "missing": missing}

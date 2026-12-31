"""deal_ranker (ADR 0006 §3): pure Python, deterministic.

score = 0.5·value + 0.2·condition + 0.2·distance + 0.1·freshness, each component in [0, 1].
value = (market_estimate − price) / market_estimate, mapped as clamp(0.5 + value, 0, 1).
Reasons are built from these numbers only. Only ids returned by listing_search this turn are accepted.
"""
from __future__ import annotations

import datetime as dt

W_VALUE, W_COND, W_DIST, W_FRESH = 0.5, 0.2, 0.2, 0.1
COND_SCORE = {"new": 1.0, "like_new": 0.85, "good": 0.65, "fair": 0.4, "poor": 0.15}
COND_LABEL = {"new": "new", "like_new": "like new", "good": "good", "fair": "fair", "poor": "poor"}
AT_MARKET = 0.03


def _days_old(created_at, now):
    try:
        t = dt.datetime.fromisoformat(str(created_at).replace("Z", "+00:00"))
    except ValueError:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.timezone.utc)
    return max(0, (now - t).days)


def _age_text(months):
    if months is None:
        return ""
    if months < 12:
        return f" for a {months}-month-old one"
    y = round(months / 12)
    return f" for a {y}-year-old one"


def score_deal(c: dict, estimate: int | None, *, city: str | None, now: dt.datetime) -> dict:
    price = c["price"]
    reasons = []
    value = None
    if estimate:
        value = (estimate - price) / estimate
        diff = abs(estimate - price)
        if value > AT_MARKET:
            reasons.append(f"₹{diff:,} ({round(value * 100)}%) below market{_age_text(c.get('age_months'))}")
        elif value < -AT_MARKET:
            reasons.append(f"₹{diff:,} ({round(-value * 100)}%) above the market estimate")
        else:
            reasons.append("Priced about at market")
        v = min(1.0, max(0.0, 0.5 + value))
    else:
        reasons.append("No market estimate yet for this model, ranked on condition, distance and freshness")
        v = 0.5
    cond = c.get("condition")
    cs = COND_SCORE.get(cond, 0.5)
    if cond in COND_LABEL:
        reasons.append(f"Condition: {COND_LABEL[cond]}")
    if c.get("distance_km") is not None:
        km = c["distance_km"]
        ds = max(0.0, 1 - km / 50)
        reasons.append(f"{km:g} km from you")
    elif city:
        ds = 1.0 if c.get("same_city") else 0.2
        if c.get("same_city"):
            reasons.append(f"In {city}")
    else:
        ds = 0.5
    days = _days_old(c.get("created_at"), now)
    fs = 0.5 if days is None else max(0.0, 1 - days / 30)
    if days is not None:
        reasons.append("Listed today" if days == 0 else f"Listed {days} day{'s' if days != 1 else ''} ago")
    score = W_VALUE * v + W_COND * cs + W_DIST * ds + W_FRESH * fs
    return {"listing_id": c["listing_id"], "title": c.get("title"), "price": price, "city": c.get("city"),
            "distance_km": c.get("distance_km"), "condition": cond, "image": c.get("image"),
            "market_estimate": estimate, "below_market_pct": round(value * 100, 1) if value is not None else None,
            "reasons": reasons, "score": round(score, 4)}


def rank(candidates: list[dict], estimates: dict, *, city: str | None = None, now: dt.datetime | None = None,
         limit: int = 10) -> list[dict]:
    """``estimates`` maps listing_id -> market estimate (or None). Candidates without a price are skipped."""
    now = now or dt.datetime.now(dt.timezone.utc)
    seen, out = set(), []
    for c in candidates:
        lid = c.get("listing_id")
        if not isinstance(lid, int) or lid in seen or not isinstance(c.get("price"), (int, float)) or c["price"] <= 0:
            continue
        seen.add(lid)
        out.append(score_deal({**c, "price": int(c["price"])}, estimates.get(lid), city=city, now=now))
    out.sort(key=lambda d: (-d["score"], d["price"], d["listing_id"]))
    return out[:limit]


def only_from(ranked: list[dict], candidates: list[dict]) -> list[dict]:
    """Never invent listings: keep only ids listing_search returned this turn."""
    ids = {c.get("listing_id") for c in candidates}
    return [d for d in ranked if d["listing_id"] in ids]

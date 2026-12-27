"""Buyer intake: broker-style slots from free text (rules; ADR 0006 §3). Same conversation rules as the seller."""
from __future__ import annotations

import re

from seller.agent.clarify import DONT_KNOW_RE, MAX_PER_TURN, MAX_TURNS, STOP_RE, STOP_MAX_WORDS
from seller.agent.understand import CONDITIONS, rules

SLOTS = ("category", "brand", "model", "budget_min", "budget_max", "must_haves", "condition_min", "city",
         "max_distance_km", "urgency")
QUESTIONS = {
    "what": "What are you looking for? (e.g. “Honda Shine”, “iPhone 13 128GB”, “3-seater sofa”)",
    "budget_max": "What's your budget? A max is enough (e.g. “under 50k” or “40–45k”).",
    "city": "Which city should I look in?",
    "condition_min": "Any minimum condition? (new / like new / good / fair)",
}
CHOICES = {"budget_max": ["Under 20k", "Under 50k", "Under 1 lakh"], "condition_min": ["Like new", "Good", "Any"],
           "city": ["Mumbai", "Delhi", "Bangalore", "Pune"]}
OPTIONAL_ORDER = ("city",)   # one optional follow-up at most; condition is offered as a refine chip

_UNIT = r"(k|K|thousand|hazaar|hazar|hajar|l|L|lakh|lakhs|lac|lacs)"
_AMT = rf"(?:₹|rs\.?|inr)?\s*(\d+(?:[.,]\d+)*)\s*{_UNIT}?"
MAX_RE = re.compile(rf"(?:under|below|upto|up to|max(?:imum)?|within|less than|budget(?: is| of)?|tak|se kam)\s*{_AMT}", re.I)
MAX_AFTER_RE = re.compile(rf"{_AMT}\s*(?:tak|se kam|or less|max|budget)", re.I)
RANGE_RE = re.compile(rf"{_AMT}\s*(?:-|–|to|se)\s*{_AMT}", re.I)
AROUND_RE = re.compile(rf"(?:around|about|approx\.?|lagbhag|near)\s*{_AMT}", re.I)
MIN_RE = re.compile(rf"(?:above|over|more than|at least|min(?:imum)?)\s*{_AMT}", re.I)
MUST_WORDS = {"bill": "with bill", "warranty": "warranty", "box": "original box", "charger": "charger",
              "abs": "ABS", "disc": "disc brake", "insurance": "insurance", "5g": "5G", "single owner": "single owner",
              "first owner": "first owner"}
URGENT_RE = re.compile(r"urgent|asap|today|aaj|jaldi|this week|immediately", re.I)
COND_WORDS = [("like new", "like_new"), ("mint", "like_new"), ("excellent", "like_new"), ("new", "new"),
              ("good", "good"), ("achha", "good"), ("theek", "fair"), ("fair", "fair"), ("any", None)]


def _amount(num: str, unit: str | None, unit_hint: str | None = None) -> int | None:
    try:
        n = float(num.replace(",", ""))
    except ValueError:
        return None
    u = (unit or unit_hint or "").lower()
    if u in ("k", "thousand", "hazaar", "hazar", "hajar"):
        n *= 1000
    elif u in ("l", "lakh", "lakhs", "lac", "lacs"):
        n *= 100000
    n = int(round(n))
    return n if 500 <= n <= 100_000_000 else None


def parse_budget(text: str) -> dict:
    t = text or ""
    m = RANGE_RE.search(t)
    if m:
        lo_unit = m.group(2) or m.group(4)       # "40-45k": the unit applies to both
        lo, hi = _amount(m.group(1), lo_unit), _amount(m.group(3), m.group(4) or m.group(2))
        if lo and hi and lo < hi:
            return {"budget_min": lo, "budget_max": hi}
    for rx in (MAX_RE, MAX_AFTER_RE):
        m = rx.search(t)
        if m and (v := _amount(m.group(1), m.group(2))):
            return {"budget_max": v}
    m = AROUND_RE.search(t)
    if m and (v := _amount(m.group(1), m.group(2))):
        return {"budget_min": int(v * 0.8), "budget_max": int(v * 1.1)}
    m = MIN_RE.search(t)
    if m and (v := _amount(m.group(1), m.group(2))):
        return {"budget_min": v}
    # a bare amount with a unit / ₹ ("50k", "₹45,000", "1.2 lakh") as the whole answer to the budget question
    m = re.fullmatch(rf"\s*{_AMT}\s*", t, re.I)
    if m and (m.group(2) or re.search(r"₹|rs|inr", t, re.I) or len(m.group(1).replace(",", "")) >= 4):
        if v := _amount(m.group(1), m.group(2)):
            return {"budget_max": v}
    return {}


def parse_condition(text: str) -> str | None | bool:
    t = (text or "").lower()
    for word, val in COND_WORDS:
        if re.search(rf"\b{re.escape(word)}\b", t):
            return val
    return False


def extract(text: str, *, asked: list[str] | None = None) -> dict:
    """Slots stated in ``text`` (only what it is sure about)."""
    r = rules(text or "")
    out = {k: r[k] for k in ("category", "brand", "model", "city") if r.get(k)}
    if r.get("storage"):
        out["must_haves"] = [r["storage"]]
    out.update(parse_budget(text))
    low = (text or "").lower()
    musts = [label for w, label in MUST_WORDS.items() if re.search(rf"\b{re.escape(w)}\b", low)]
    if musts:
        out["must_haves"] = list(dict.fromkeys((out.get("must_haves") or []) + musts))
    if "condition_min" in (asked or []) or re.search(r"condition|like new|mint", low):
        c = parse_condition(text)
        if c is not False:
            out["condition_min"] = c
    elif r.get("condition") in CONDITIONS:
        out["condition_min"] = r["condition"]
    if URGENT_RE.search(low):
        out["urgency"] = "high"
    m = re.search(r"(\d{1,3})\s*km\b", low)
    if m and re.search(r"within|near|paas|around", low):
        out["max_distance_km"] = int(m.group(1))
    return out


def merge(slots: dict, new: dict) -> dict:
    """Corrections win; lists accumulate."""
    out = dict(slots)
    for k, v in new.items():
        if k == "must_haves":
            out[k] = list(dict.fromkeys((out.get(k) or []) + list(v)))
        elif v is not None or k == "condition_min":
            out[k] = v
    if out.get("budget_min") and out.get("budget_max") and out["budget_min"] > out["budget_max"]:
        out["budget_min"] = None
    return out


def has_what(slots: dict) -> bool:
    return bool(slots.get("category") or slots.get("model") or slots.get("brand"))


def missing_critical(slots: dict, unknown=()) -> list[str]:
    miss = []
    if not has_what(slots) and "what" not in unknown:
        miss.append("what")
    if not slots.get("budget_max") and "budget_max" not in unknown:
        miss.append("budget_max")
    return miss


def next_questions(slots: dict, unknown=(), asked=()) -> list[str]:
    """≤ 2 per turn: critical first, then at most one optional slot never asked before."""
    qs = missing_critical(slots, unknown)
    for f in OPTIONAL_ORDER:
        if len(qs) < MAX_PER_TURN and not slots.get(f) and f not in unknown and f not in asked and qs:
            qs.append(f)
    return qs[:MAX_PER_TURN]


def is_stop(text: str, filled_new: bool) -> bool:
    return bool(STOP_RE.search(text or "")) and (len((text or "").split()) <= STOP_MAX_WORDS or not filled_new)


def dont_know(text: str) -> bool:
    return bool(DONT_KNOW_RE.search(text or ""))


def describe(slots: dict) -> str:
    what = " ".join(x for x in (slots.get("brand"), slots.get("model")) if x) or slots.get("category") or "item"
    if slots.get("model") and slots.get("brand") and slots["model"].lower().startswith(slots["brand"].lower()):
        what = slots["model"]
    return what


def ack(slots: dict) -> str:
    parts = [describe(slots)] if has_what(slots) else []
    if slots.get("budget_max"):
        lo = slots.get("budget_min")
        parts.append(f"₹{lo:,}–₹{slots['budget_max']:,}" if lo else f"under ₹{slots['budget_max']:,}")
    if slots.get("city"):
        parts.append(f"in {slots['city']}")
    if slots.get("must_haves"):
        parts.append("with " + ", ".join(slots["must_haves"]))
    return ("Got it: " + ", ".join(parts) + ".") if parts else ""



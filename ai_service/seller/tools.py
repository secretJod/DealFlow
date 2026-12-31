"""Seller Assistant tools and validators (ADR 0003, #107): used as LangGraph nodes in workflow.py.


The AI never publishes and never sees phone/WhatsApp numbers: the frontend saves them straight to the
draft and the graph only receives ``{"type": "contact_saved", "phone": true, "whatsapp": true}``.
"""
from __future__ import annotations

import re
from typing import Callable

from . import research as research_mod

MAX_RESEARCH_ATTEMPTS = 3
VERSION = 1

CONDITIONS = {
    "new": "new", "brand new": "new", "sealed": "new", "unused": "new",
    "like new": "like_new", "like_new": "like_new", "mint": "like_new", "excellent": "like_new",
    "good": "good", "used": "good", "working": "good",
    "fair": "fair", "ok": "fair", "okay": "fair", "average": "fair",
    "poor": "poor", "bad": "poor", "damaged": "poor", "broken": "poor",
    "for parts": "poor", "for_parts": "poor", "parts only": "poor", "not working": "poor",
}

# Path A asks for these in order (ADR 0003 §3). photos/contact are collected by the UI, not by chat.
SELF_FIELDS = ["title", "category", "condition", "price", "location", "description", "photos", "contact"]
# Path B: what research needs before it can run.
# Age and variant come before research: they decide which comparables are real matches (demo bug #4).
HELP_FIELDS = ["title", "category", "condition", "variant", "age_months"]
OPTIONAL = {"description", "variant"}
UI_FIELDS = {"photos", "contact"}

QUESTIONS = {
    "title": "What are you selling? Give a short title, e.g. \"iPhone 13 128GB Blue\".",
    "category": "Which category is it in (e.g. Mobiles, Electronics, Furniture, Vehicles, Fashion)?",
    "condition": "What condition is it in: new, like new, good, fair or poor?",
    "variant": "Which exact model/variant is it (e.g. storage \"128GB\", size, Pro/Max)? Say \"none\" if it has none.",
    "age_months": "How old is it (e.g. \"8 months\" or \"2 years\")?",
    "price": "What price do you want to ask (in ₹)?",
    "location": "Where is the item located (city / area)?",
    "description": "Anything else a buyer should know (age, accessories, bill, defects)? Say \"skip\" to leave it out.",
    "photos": "Please add at least one photo using the upload button.",
    "contact": "Add your phone / WhatsApp number in the contact form and tick the consent box. It's only shown "
               "to logged-in buyers who click \"Show number\".",
    "details": "Tell me more so I can price it better: {missing}.",
}

PHONE_RE = re.compile(r"(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}")


# --------------------------------------------------------------------------- validation
def _clean(text) -> str:
    return " ".join(str(text or "").split())


def validate(field_name: str, text: str):
    """Return (value, error). Never raises."""
    t = _clean(text)
    if field_name in ("description", "variant") and t.lower() in {"skip", "no", "none", "-", "", "n/a", "na"}:
        return "", None
    if PHONE_RE.search(t):
        return None, "Please don't type phone numbers in chat. Use the contact form instead."
    if field_name == "title":
        return (t, None) if 3 <= len(t) <= 120 else (None, "The title should be 3–120 characters.")
    if field_name == "category":
        return (t.title(), None) if 2 <= len(t) <= 50 else (None, "Please give a category (2–50 characters).")
    if field_name == "condition":
        key = t.lower().replace("-", " ").strip(". !")
        if key in CONDITIONS:
            return CONDITIONS[key], None
        return None, "Please choose one of: new, like new, good, fair, poor."
    if field_name == "price":
        return parse_price(t)
    if field_name == "age_months":
        return parse_age(t)
    if field_name == "variant":
        return (t[:60], None) if len(t) <= 60 else (None, "Please keep the variant short (max 60 characters).")
    if field_name == "location":
        return (t, None) if 2 <= len(t) <= 80 else (None, "Please give a city or area.")
    if field_name == "description":
        return (t[:2000], None)
    return t, None


def parse_age(text: str):
    """'8 months' -> 8, '2 years' -> 24, '1.5 yrs' -> 18, 'new'/'unused' -> 0."""
    t = text.lower()
    if re.search(r"\b(new|unused|sealed|brand new)\b", t) and not re.search(r"\d", t):
        return 0, None
    m = re.search(r"(\d+(?:\.\d+)?)\s*(years?|yrs?|y|months?|mos?|m|weeks?|w)?\b", t)
    if not m:
        return None, "Please tell me the age, e.g. \"8 months\" or \"2 years\"."
    n, unit = float(m.group(1)), (m.group(2) or "m")
    months = n * 12 if unit.startswith("y") else n / 4.345 if unit.startswith("w") else n
    if months > 600:
        return None, "That age looks too large. Please give it in months or years."
    return int(round(months)), None


def parse_price(text: str):
    t = text.lower().replace("₹", " ").replace("rs.", " ").replace("rs", " ").replace("inr", " ")
    m = re.search(r"(\d{1,3}(?:,\d{2,3})+|\d+(?:\.\d+)?)\s*(k|thousand|lakhs?|lacs?|l)?\b", t)
    if not m:
        return None, "Please enter the price as a number, e.g. 25000 or 25k."
    value = float(m.group(1).replace(",", ""))
    unit = (m.group(2) or "")
    value *= 1e3 if unit in ("k", "thousand") else 1e5 if unit.startswith(("l", "lac", "lakh")) else 1
    value = int(round(value))
    if not (1 <= value <= 100_000_000):
        return None, "That price looks out of range."
    return value, None


# --------------------------------------------------------------------------- tools
def build_ad(fields: dict, *, photos: int, has_phone: bool, has_whatsapp: bool) -> dict:
    """Tool build_ad(fields): validate everything and render the preview card. Does NOT publish."""
    errors = []
    for f in ("title", "category", "condition", "price", "location"):
        if fields.get(f) in (None, ""):
            errors.append(f)
    if photos < 1:
        errors.append("photos")
    if not (has_phone or has_whatsapp):
        errors.append("contact")
    card = {
        "title": fields.get("title"), "category": fields.get("category"), "condition": fields.get("condition"),
        "price": fields.get("price"), "currency": "INR", "location": fields.get("location"),
        "description": fields.get("description") or "", "price_source": fields.get("price_source", "self"),
        "photos": photos, "has_phone": has_phone, "has_whatsapp": has_whatsapp,
    }
    return {"ok": not errors, "errors": errors, "card": card}


def format_inr(n) -> str:
    """Indian digit grouping: 123456 -> ₹1,23,456."""
    s = str(int(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = f"{head},{tail}"
    return f"₹{s}"


def template_proposal(est: dict) -> str:
    lines = [f"**Suggested price: {format_inr(est['suggested'])}**",
             f"Typical range: {format_inr(est['low'])} – {format_inr(est['high'])} "
             f"(based on {est['n']} sources, confidence: {est['confidence']})."]
    if est.get("sources"):
        lines.append("Sources:")
        for s in est["sources"]:
            lines.append(f"- {s['title'] or s['source']}: {format_inr(s['price'])} ({s['source']})")
    return "\n".join(lines)


def proposal_is_grounded(text: str, est: dict) -> bool:
    """Every ₹ amount the LLM writes must be one we computed (ADR 0003 decision 4)."""
    allowed = {est.get("suggested"), est.get("low"), est.get("high")} | {s["price"] for s in est.get("sources", [])}
    for value in research_mod.parse_inr(text):
        if value not in allowed:
            return False
    return True


def make_proposal(est: dict, details: dict, llm: Callable | None):
    """LLM explains the computed numbers; fall back to the template if it fails or invents a number."""
    if llm is None:
        return template_proposal(est), {"llm": "none"}
    try:
        text, usage = llm(est, details)
    except Exception as exc:  # timeout, not configured, API error
        return template_proposal(est), {"llm": f"fallback:{type(exc).__name__}"}
    if not text or not proposal_is_grounded(text, est) or format_inr(est["suggested"]) not in text:
        return template_proposal(est), {"llm": "fallback:ungrounded", **(usage or {})}
    return text, {"llm": "ok", **(usage or {})}



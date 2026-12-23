"""Seller Assistant agent graph (ADR 0003 §3, issue #107).

An explicit, stateless state machine: ``step(state, event) -> StepResult``. Django keeps ``state``
on the draft Listing (``agent_state``) and sends it back with every event. The AI never publishes
and never sees phone/WhatsApp numbers: the frontend saves them straight to the draft and tells us
only ``{"type": "contact_saved", "phone": true, "whatsapp": true}``.

Nodes: choose_path → collect_details → research → propose → decide → ad_builder → preview → (publish: Django)
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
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
}

# Path A asks for these in order (ADR 0003 §3). photos/contact are collected by the UI, not by chat.
SELF_FIELDS = ["title", "category", "condition", "price", "location", "description", "photos", "contact"]
# Path B: what research needs before it can run.
HELP_FIELDS = ["title", "category", "condition"]
OPTIONAL = {"description"}
UI_FIELDS = {"photos", "contact"}

QUESTIONS = {
    "title": "What are you selling? Give a short title, e.g. \"iPhone 13 128GB Blue\".",
    "category": "Which category is it in (e.g. Mobiles, Electronics, Furniture, Vehicles, Fashion)?",
    "condition": "What condition is it in: new, like new, good, fair or poor?",
    "price": "What price do you want to ask (in ₹)?",
    "location": "Where is the item located (city / area)?",
    "description": "Anything else a buyer should know (age, accessories, bill, defects)? Say \"skip\" to leave it out.",
    "photos": "Please add at least one photo using the upload button.",
    "contact": "Add your phone / WhatsApp number in the contact form and tick the consent box. It's only shown "
               "to logged-in buyers who click \"Show number\".",
    "details": "Tell me more so I can price it better: {missing}.",
}

PHONE_RE = re.compile(r"(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}")


@dataclass
class StepResult:
    state: dict
    reply: str
    ui: dict = field(default_factory=dict)        # what the frontend should render next
    actions: list[str] = field(default_factory=list)  # what Django must do (e.g. reserve_research_attempt)
    usage: dict = field(default_factory=dict)

    def to_dict(self):
        return {"state": self.state, "reply": self.reply, "ui": self.ui, "actions": self.actions, "usage": self.usage}


def new_state() -> dict:
    return {"version": VERSION, "node": "choose_path", "path": None, "fields": {}, "pending_field": None,
            "research_attempts": 0, "last_research": None, "has_phone": False, "has_whatsapp": False,
            "photos": 0, "extra_details": []}


# --------------------------------------------------------------------------- validation
def _clean(text) -> str:
    return " ".join(str(text or "").split())


def validate(field_name: str, text: str):
    """Return (value, error). Never raises."""
    t = _clean(text)
    if field_name == "description" and t.lower() in {"skip", "no", "none", "-", ""}:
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
    if field_name == "location":
        return (t, None) if 2 <= len(t) <= 80 else (None, "Please give a city or area.")
    if field_name == "description":
        return (t[:2000], None)
    return t, None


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


# --------------------------------------------------------------------------- graph
def _next_missing(state) -> str | None:
    order = SELF_FIELDS if state["path"] == "self" else HELP_FIELDS
    for f in order:
        if f == "photos":
            if state["photos"] < 1:
                return f
        elif f == "contact":
            if not (state["has_phone"] or state["has_whatsapp"]):
                return f
        elif f not in state["fields"] and not (f in OPTIONAL and f in state.get("skipped", [])):
            return f
    return None


def _ask(state, f, prefix="") -> StepResult:
    state["node"] = "collect_details"
    state["pending_field"] = f
    ui = {"type": "upload_photos"} if f == "photos" else {"type": "contact_form"} if f == "contact" else \
         {"type": "choices", "options": ["new", "like new", "good", "fair", "poor"]} if f == "condition" else \
         {"type": "text", "field": f}
    return StepResult(state, (prefix + " " if prefix else "") + QUESTIONS[f], ui)


def _continue_collect(state, prefix="") -> StepResult:
    f = _next_missing(state)
    if f:
        return _ask(state, f, prefix)
    if state["path"] == "help" and state["node"] != "ad_builder" and "price" not in state["fields"]:
        return _to_research(state, prefix)
    return _ad_builder(state, prefix)


def _to_research(state, prefix="") -> StepResult:
    if state["research_attempts"] >= MAX_RESEARCH_ATTEMPTS:
        return _exhausted(state)
    state["node"] = "research"
    state["pending_field"] = None
    # Django reserves an attempt (server-side cap), then sends {"type": "run_research"}.
    return StepResult(state, (prefix + " " if prefix else "") + "Thanks! Let me research the market price…",
                      {"type": "loading"}, actions=["reserve_research_attempt"])


def _exhausted(state) -> StepResult:
    state["node"] = "decide"
    return StepResult(state, f"You've used all {MAX_RESEARCH_ATTEMPTS} research tries for this listing. "
                             "Let's set the details and price yourself.",
                      {"type": "choices", "options": ["own"]})


def _run_research(state, research_fn) -> StepResult:
    details = {k: v for k, v in state["fields"].items() if k not in ("phone", "whatsapp")}
    if state["extra_details"]:
        details["description"] = " ".join(filter(None, [details.get("description", "")] + state["extra_details"]))
    est = research_fn(details)
    est = est.to_dict() if hasattr(est, "to_dict") else est
    state["research_attempts"] += 1
    state["last_research"] = est
    state["node"] = "propose"
    return est


def _propose(state, est, llm) -> StepResult:
    left = MAX_RESEARCH_ATTEMPTS - state["research_attempts"]
    state["node"] = "decide"
    options = ["approve", "own"] + (["retry"] if left > 0 else [])
    if est.get("suggested") is None:
        missing = ", ".join(research_mod.ASKABLE[m] for m in est.get("missing", []) if m in research_mod.ASKABLE)
        options = [o for o in options if o != "approve"]
        text = "I couldn't find enough reliable prices for this item yet."
        if missing and left > 0:
            text += f" Retry with more detail ({missing}), or set your own price."
        return StepResult(state, text, {"type": "choices", "options": options, "attempts_left": left},
                          usage={"research": est.get("usage", {})})
    text, llm_usage = make_proposal(est, state["fields"], llm)
    ui = {"type": "proposal", "suggested": est["suggested"], "low": est["low"], "high": est["high"],
          "currency": "INR", "confidence": est["confidence"], "sources": est.get("sources", []),
          "options": options, "attempts_left": left}
    return StepResult(state, text, ui, usage={"research": est.get("usage", {}), **llm_usage})


def _ad_builder(state, prefix="") -> StepResult:
    state["node"] = "ad_builder"
    res = build_ad(state["fields"], photos=state["photos"], has_phone=state["has_phone"],
                   has_whatsapp=state["has_whatsapp"])
    if not res["ok"]:
        return _ask(state, res["errors"][0], prefix)
    state["node"] = "preview"
    state["pending_field"] = None
    return StepResult(state, (prefix + " " if prefix else "") +
                      "Here's a preview of your ad. Click **Publish** when you're happy, or tell me what to change.",
                      {"type": "preview", "card": res["card"], "options": ["publish", "edit"]})


def step(state: dict | None, event: dict, *, research_fn: Callable | None = None,
         llm: Callable | None = None) -> StepResult:
    """Advance the graph by one user event. Pure apart from research_fn/llm."""
    state = copy.deepcopy(state) if state else new_state()
    state.setdefault("skipped", [])
    research_fn = research_fn or research_mod.research
    etype = (event or {}).get("type")
    node = state["node"]

    # Events valid in any node --------------------------------------------------
    if etype == "photos_saved":
        state["photos"] = max(0, int(event.get("count", 0)))
        return _continue_collect(state, "Photos saved.") if node in ("collect_details", "ad_builder") else \
            StepResult(state, "Photos saved.")
    if etype == "contact_saved":
        state["has_phone"] = bool(event.get("phone"))
        state["has_whatsapp"] = bool(event.get("whatsapp"))
        return _continue_collect(state, "Contact details saved.") if node in ("collect_details", "ad_builder") \
            else StepResult(state, "Contact details saved.")
    if etype == "research_exhausted":  # Django's server-side cap said no
        state["research_attempts"] = max(state["research_attempts"], MAX_RESEARCH_ATTEMPTS)
        return _exhausted(state)

    if node == "choose_path":
        if etype != "choose" or event.get("path") not in ("self", "help"):
            return StepResult(state, "Do you want to **list it yourself** or should I **help you sell** "
                                     "(research a good price first)?",
                              {"type": "choices", "options": ["self", "help"]})
        state["path"] = event["path"]
        return _continue_collect(state)

    if node == "collect_details":
        if etype != "answer":
            return _ask(state, state["pending_field"] or _next_missing(state) or "title")
        f = state["pending_field"]
        if f in UI_FIELDS:
            return _ask(state, f)
        if f == "details":  # retry: extra info for the research node
            text = _clean(event.get("text"))
            if PHONE_RE.search(text):
                return _ask_details(state, "Please don't type phone numbers in chat.")
            if text:
                state["extra_details"].append(text[:500])
            return _to_research(state)
        value, error = validate(f, event.get("text"))
        if error:
            return _ask(state, f, error)
        if f == "description" and value == "":
            state["skipped"].append("description")
        else:
            state["fields"][f] = value
            if f == "price":
                state["fields"]["price_source"] = "self"
        return _continue_collect(state)

    if node == "research":
        if etype != "run_research":
            return StepResult(state, "Still researching…", {"type": "loading"}, actions=["reserve_research_attempt"])
        est = _run_research(state, research_fn)
        return _propose(state, est, llm)

    if node == "decide":
        exhausted = state["research_attempts"] >= MAX_RESEARCH_ATTEMPTS
        est = state.get("last_research") or {}
        if etype == "approve" and est.get("suggested") is not None:
            state["fields"]["price"] = est["suggested"]
            state["fields"]["price_source"] = "ai_suggested"
            state["path"] = "self"  # remaining fields are collected like path A
            return _continue_collect(state, f"Great, {format_inr(est['suggested'])} it is.")
        if etype == "reject" and event.get("choice") == "own" or etype == "own":
            state["path"] = "self"
            return _continue_collect(state, "No problem, let's set it up your way.")
        if etype == "reject" and event.get("choice") == "retry" or etype == "retry":
            if exhausted:
                return _exhausted(state)
            if event.get("text"):
                text = _clean(event["text"])
                if not PHONE_RE.search(text):
                    state["extra_details"].append(text[:500])
                return _to_research(state)
            return _ask_details(state)
        return StepResult(state, "Please choose: approve the price, set your own, or retry the research.",
                          {"type": "choices", "options": (["own"] if exhausted else ["approve", "own", "retry"])})

    if node == "preview":
        if etype == "edit" and event.get("field") in SELF_FIELDS:
            f = event["field"]
            state["fields"].pop(f, None)
            if f == "description" and "description" in state["skipped"]:
                state["skipped"].remove("description")
            return _ask(state, f)
        return StepResult(state, "Click **Publish** to list your ad, or tell me which field to edit.",
                          {"type": "preview", "card": build_ad(state["fields"], photos=state["photos"],
                                                               has_phone=state["has_phone"],
                                                               has_whatsapp=state["has_whatsapp"])["card"],
                           "options": ["publish", "edit"]})

    return StepResult(state, "Let's continue.", {})


def _ask_details(state, prefix="") -> StepResult:
    est = state.get("last_research") or {}
    missing = [research_mod.ASKABLE[m] for m in est.get("missing", []) if m in research_mod.ASKABLE] or \
              ["exact model/variant, age, and what's included"]
    state["node"] = "collect_details"
    state["pending_field"] = "details"
    return StepResult(state, (prefix + " " if prefix else "") + QUESTIONS["details"].format(missing=", ".join(missing)),
                      {"type": "text", "field": "details"})

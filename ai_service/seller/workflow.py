"""AI Seller Assistant as a LangGraph StateGraph (client decision; ADR 0003, #107).

* Every seller decision is a human-in-the-loop ``interrupt()``; Django resumes the thread with
  ``Command(resume=event)``. Publishing happens only after an explicit ``{"type": "publish"}`` resume.
* Persistence: a Postgres checkpointer (``langgraph-checkpoint-postgres``), thread_id = ``seller:<draft_id>``,
  so a seller can come back later and the AI service can restart without losing a conversation.
* The node logic reuses ``seller.tools`` (validation, build_ad, proposals) and ``seller.research``.

Nodes: choose_path → collect_details ⟲ → research → propose → decide → ad_builder → write_ad → preview → publish
"""
from __future__ import annotations

import logging
import inspect
import os
import time
from typing import Any, Callable, Literal, Optional, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from . import ad_writer as AW
from . import market as MK
from . import research as research_mod
from . import tools as T
from .agent import clarify as AC
from .agent import combine as AX
from .agent import extract as AE
from .agent import plan as AP
from .agent import slots as AS
from .agent import understand as AU

log = logging.getLogger("seller.workflow")

MAX_RESEARCH_ATTEMPTS = T.MAX_RESEARCH_ATTEMPTS
EXHAUSTED_MSG = (f"You've used all {MAX_RESEARCH_ATTEMPTS} research tries for this listing. "
                 "Let's set the details and price yourself.")
FLAG_EVENTS = {"photos_saved", "contact_saved", "research_exhausted"}

Decision = Literal["approve", "reject_self", "retry", "give_up", "researched", "edit", "publish", "published",
                   "rewrite", "text_chosen"]


class SellerState(TypedDict, total=False):
    path: Optional[Literal["self", "help"]]
    fields: dict[str, Any]              # draft fields (never phone/whatsapp numbers)
    missing_fields: list[str]
    pending_field: Optional[str]        # "details" while a retry waits for more info
    research_attempts: int              # max 3; Django enforces it too
    extra_details: list[str]
    last_research: Optional[dict]       # research.Estimate as dict
    research_runs: int                  # every research run (varies the query); attempts count only new results
    proposal: Optional[dict]            # {"text", "ui", "usage"}
    decision: Optional[Decision]
    has_phone: bool
    has_whatsapp: bool
    photos: int
    skipped: list[str]
    card: Optional[dict]
    notice: str                         # message prepended to the next question
    published: bool
    # write_ad (client requirement 2026-12-24): AI-written ad text, never new facts
    ai_text: Optional[dict]             # {"title", "description"} or None (fallback to original)
    edited_text: Optional[dict]         # seller's own edits of the shown text
    text_source: Literal["original", "ai", "edited"]
    rewrites: int                       # max 3
    ad_status: str                      # ok | none | fallback:<reason>
    ad_facts_key: Optional[str]         # facts the current ai_text was written from
    rewrite_requested: bool
    ad_usage: dict                      # last write_ad call: status, problems, tokens, latency
    # help-path web-research agent (ADR 0003 §8.2)
    free_text: str                      # first help message (checkpoint only; never sent to Tavily/Django)
    understood: dict
    understand_tries: int
    clarify_asked: list[str]
    clarify_turns: int
    clarify_done: bool                  # seller said "that's all / bas" (ADR 0003 §9 stop rule)
    unknown_slots: list[str]            # "don't know": never asked again (never a REQUIRED slot)
    details_confirmed: bool             # ADR 0003 §10.3: summary card confirmed -> research may start
    help_fields: list[str]              # REQUIRED slots the seller said "don't know" to (help mode)
    corrected: bool                     # last answer changed a known slot -> "Updated: …"
    agent_failed: bool                  # LLM+rules couldn't read the item: fall back to collect_details
    extra_merged: int                   # extra_details already merged into understood
    queries: list[str]
    query_domains: Optional[list[str]]
    query_history: list[list[str]]
    pages: list[dict]                   # cleared after extract_prices (keeps checkpoints small)
    web_missing: list[str]
    web_usage: dict
    web_prices: list[dict]
    kb_prices: list[dict]               # market_price rows as points (ADR 0005)
    kb_new_prices: list[dict]
    kb_enough: bool
    new_prices: list[dict]
    timings_ms: dict


def initial_state() -> SellerState:
    return {"path": None, "fields": {}, "missing_fields": [], "pending_field": None, "research_attempts": 0, "research_runs": 0,
            "extra_details": [], "last_research": None, "proposal": None, "decision": None, "has_phone": False,
            "has_whatsapp": False, "photos": 0, "skipped": [], "card": None, "notice": "", "published": False,
            "ai_text": None, "edited_text": None, "text_source": "original", "rewrites": 0, "ad_status": "none",
            "ad_facts_key": None, "rewrite_requested": False}


# --------------------------------------------------------------------------- helpers
def _prefix(state, text):
    return f"{state['notice']} {text}".strip() if state.get("notice") else text


def _flag_update(state, ev) -> dict | None:
    """Out-of-band events that can arrive at any interrupt."""
    t = (ev or {}).get("type")
    if t == "photos_saved":
        return {"photos": max(0, int(ev.get("count", 0))), "notice": "Photos saved."}
    if t == "contact_saved":
        # Booleans from the event win; if absent, keep what Django mirrored from the DB (state update).
        phone, wa = ev.get("phone"), ev.get("whatsapp")
        has_phone = phone if isinstance(phone, bool) else bool(state.get("has_phone"))
        has_wa = wa if isinstance(wa, bool) else bool(state.get("has_whatsapp"))
        return {"has_phone": has_phone, "has_whatsapp": has_wa, "notice": "Contact details saved."}
    if t == "research_exhausted":
        return {"research_attempts": max(state.get("research_attempts", 0), MAX_RESEARCH_ATTEMPTS)}
    return None


def next_missing(state) -> str | None:
    order = T.SELF_FIELDS if state.get("path") == "self" else T.HELP_FIELDS
    fields = state.get("fields", {})
    for f in order:
        if f == "photos":
            if state.get("photos", 0) < 1:
                return f
        elif f == "contact":
            if not (state.get("has_phone") or state.get("has_whatsapp")):
                return f
        elif f not in fields and not (f in T.OPTIONAL and f in state.get("skipped", [])):
            return f
    return None


def _ui_for(f):
    if f == "photos":
        return {"type": "upload_photos"}
    if f == "contact":
        return {"type": "contact_form"}
    if f == "condition":
        return {"type": "choices", "options": ["new", "like new", "good", "fair", "poor"]}
    return {"type": "text", "field": f}


def _details_question(state):
    est = state.get("last_research") or {}
    missing = [research_mod.ASKABLE[m] for m in est.get("missing", []) if m in research_mod.ASKABLE] or \
              ["exact model/variant, age, and what's included"]
    return T.QUESTIONS["details"].format(missing=", ".join(missing))


# --------------------------------------------------------------------------- nodes
def choose_path(state: SellerState):
    ev = interrupt({"node": "choose_path", "reply": "Do you want to **list it yourself** or should I **help you sell** "
                                                    "(research a good price first)?",
                    "ui": {"type": "choices", "options": ["self", "help"]}, "actions": []})
    if ev.get("type") == "choose" and ev.get("path") in ("self", "help"):
        return {"path": ev["path"]}
    return _flag_update(state, ev) or {}


def collect_details(state: SellerState):
    if state.get("pending_field") == "details":
        ev = interrupt({"node": "collect_details", "reply": _prefix(state, _details_question(state)),
                        "ui": {"type": "text", "field": "details"}, "actions": []})
        upd = _flag_update(state, ev)
        if upd:
            return upd
        text = T._clean(ev.get("text"))
        if T.PHONE_RE.search(text):
            return {"notice": "Please don't type phone numbers in chat."}
        extra = list(state.get("extra_details", [])) + ([text[:500]] if text else [])
        return {"extra_details": extra, "pending_field": None, "notice": ""}

    f = next_missing(state)
    if f is None:
        return {"missing_fields": []}
    ev = interrupt({"node": "collect_details", "field": f, "reply": _prefix(state, T.QUESTIONS[f]),
                    "ui": _ui_for(f), "actions": []})
    upd = _flag_update(state, ev)
    if upd:
        return upd
    if f in T.UI_FIELDS or ev.get("type") != "answer":
        return {"notice": ""}
    value, error = T.validate(f, ev.get("text"))
    if error:
        return {"notice": error}
    fields = dict(state.get("fields", {}))
    skipped = list(state.get("skipped", []))
    if f in T.OPTIONAL and value == "":
        skipped.append(f)
    else:
        fields[f] = value
        if f == "price":
            fields["price_source"] = "self"
    return {"fields": fields, "skipped": skipped, "notice": "", "missing_fields": [f]}


NOTHING_NEW_MSG = "I searched again with different wording but found nothing new, so that try didn't count."
MAX_RESEARCH_RUNS = MAX_RESEARCH_ATTEMPTS + 2   # bounds web spend when retries keep finding nothing new


def _fingerprint(est: dict):
    return (est.get("suggested"), est.get("low"), est.get("high"),
            tuple(sorted(s.get("url") or s.get("source") or "" for s in est.get("sources", []))))


def _call_research(fn: Callable, details: dict, attempt: int):
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        params = {}
    takes = "attempt" in params or any(p.kind is p.VAR_KEYWORD for p in params.values())
    return fn(details, attempt=attempt) if takes else fn(details)   # tests may pass fn(details)


def make_research_node(research_fn: Callable):
    def research(state: SellerState):
        if state.get("research_attempts", 0) >= MAX_RESEARCH_ATTEMPTS:
            return {"path": "self", "decision": "give_up", "notice": EXHAUSTED_MSG}
        # Django reserves an attempt (server-side cap) and resumes with {"type": "research"}.
        ev = interrupt({"node": "research", "reply": _prefix(state, "Thanks! Let me research the market price…"),
                        "ui": {"type": "loading"}, "actions": ["reserve_research_attempt"],
                        "event": {"type": "research"}})
        if ev.get("type") == "research_exhausted":
            return {"research_attempts": MAX_RESEARCH_ATTEMPTS, "path": "self", "decision": "give_up",
                    "notice": EXHAUSTED_MSG}
        if ev.get("type") not in ("research", "run_research"):
            return _flag_update(state, ev) or {}
        details = {k: v for k, v in state.get("fields", {}).items() if k not in ("phone", "whatsapp")}
        if state.get("extra_details"):
            details["description"] = " ".join(filter(None, [details.get("description", "")] + state["extra_details"]))
        runs = state.get("research_runs", 0) + 1
        est = _call_research(research_fn, details, runs)
        est = est.to_dict() if hasattr(est, "to_dict") else est
        prev = state.get("last_research")
        if prev and _fingerprint(prev) == _fingerprint(est):
            # Same range and sources as before: say so and DON'T spend an attempt (demo bug #3).
            return {"last_research": est, "research_runs": runs, "decision": "researched", "notice": NOTHING_NEW_MSG}
        return {"last_research": est, "research_attempts": state.get("research_attempts", 0) + 1,
                "research_runs": runs, "decision": "researched", "notice": ""}
    return research


def make_propose_node(llm: Callable | None):
    def propose(state: SellerState):
        est = state["last_research"]
        left = MAX_RESEARCH_ATTEMPTS - state.get("research_attempts", 0)
        if state.get("research_runs", 0) >= MAX_RESEARCH_RUNS:
            left = 0
        options = ["approve", "own"] + (["retry"] if left > 0 else [])
        if "reasons" in est:   # web-research agent estimate (ADR §8.3.7): numbers only from combine
            return {"proposal": agent_proposal(est, options, left), "decision": None}
        if est.get("suggested") is None:
            missing = ", ".join(research_mod.ASKABLE[m] for m in est.get("missing", []) if m in research_mod.ASKABLE)
            text = "I couldn't find enough reliable prices for this item yet."
            if missing and left > 0:
                text += f" Retry with more detail ({missing}), or set your own price."
            ui = {"type": "choices", "options": [o for o in options if o != "approve"], "attempts_left": left}
            usage = {"research": est.get("usage", {}), "llm": "none"}
        else:
            text, llm_usage = T.make_proposal(est, state.get("fields", {}), llm)
            ui = {"type": "proposal", "suggested": est["suggested"], "low": est["low"], "high": est["high"],
                  "currency": "INR", "confidence": est["confidence"], "sources": est.get("sources", []),
                  "options": options, "attempts_left": left}
            usage = {"research": est.get("usage", {}), **llm_usage}
        return {"proposal": {"text": text, "ui": ui, "usage": usage}, "decision": None}
    return propose


def decide(state: SellerState):
    p = state["proposal"]
    # Django reserved an attempt before this run; when it found nothing new, ask it to sync its counter
    # down to state.research_attempts (idempotent: it copies the number, it doesn't decrement).
    actions = ["sync_research_attempts"] if state.get("notice") == NOTHING_NEW_MSG else []
    ev = interrupt({"node": "decide", "reply": _prefix(state, p["text"]), "ui": p["ui"], "actions": actions,
                    "usage": p.get("usage", {})})
    t, choice = ev.get("type"), ev.get("choice")
    exhausted = state.get("research_attempts", 0) >= MAX_RESEARCH_ATTEMPTS
    est = state.get("last_research") or {}
    if t == "approve" and est.get("suggested") is not None:
        fields = {**state.get("fields", {}), "price": est["suggested"], "price_source": "ai_suggested"}
        return {"fields": fields, "path": "self", "decision": "approve",
                "notice": f"Great, {T.format_inr(est['suggested'])} it is."}
    # A plain reject (no choice) means "I'll set my own price" (bug D: it used to re-show the proposal).
    if (t == "reject" and choice in (None, "", "own")) or t == "own":
        return {"path": "self", "decision": "reject_self", "notice": "No problem, let's set it up your way."}
    if (t == "reject" and choice == "retry") or t == "retry":
        if exhausted:
            return {"path": "self", "decision": "give_up", "notice": EXHAUSTED_MSG}
        text = T._clean(ev.get("text"))
        if text and not T.PHONE_RE.search(text):
            return {"extra_details": list(state.get("extra_details", [])) + [text[:500]], "decision": "retry",
                    "notice": ""}
        # No extra text: only ask for details that are actually missing; otherwise re-research right
        # away with a re-phrased query (bug E: a bare retry showed "Tell me more…" every time).
        if any(m in ("brand", "variant", "age_months") for m in est.get("missing", [])):
            return {"pending_field": "details", "decision": "retry", "notice": ""}
        return {"decision": "retry", "notice": ""}
    if t == "research_exhausted":
        return {"research_attempts": MAX_RESEARCH_ATTEMPTS, "path": "self", "decision": "give_up",
                "notice": EXHAUSTED_MSG}
    if t == "edit_understood" and state.get("understood") is not None:
        return _edit_understood(state, ev, at_decide=True)
    return _flag_update(state, ev) or {}


def ad_builder(state: SellerState):
    res = T.build_ad(state.get("fields", {}), photos=state.get("photos", 0), has_phone=state.get("has_phone", False),
                     has_whatsapp=state.get("has_whatsapp", False))
    return {"card": res["card"] if res["ok"] else None, "missing_fields": res["errors"]}


def make_write_ad_node(writer: Callable | None):
    def write_ad(state: SellerState):
        """Polish title/description for BOTH paths. No interrupt; regenerates only when facts change or on rewrite."""
        fields, photos = state.get("fields", {}), state.get("photos", 0)
        notes = [state.get("free_text") or ""] + list(state.get("extra_details") or [])   # seller's own words
        key = AW.facts_key(AW.ad_facts(fields, photos, notes))
        if state.get("ad_facts_key") == key and not state.get("rewrite_requested"):
            return {}
        avoid = [state.get("ai_text")] if state.get("rewrite_requested") else None
        start = time.monotonic()
        res = AW.write_ad(fields, photos, writer, notes=notes, avoid=avoid)
        upd = {"timings_ms": _timed(state, "write_ad", start),"ai_text": res["ai"], "ad_status": res["status"], "ad_facts_key": key, "rewrite_requested": False,
               "ad_usage": {"status": res["status"], "problems": res.get("problems", []), **(res.get("usage") or {}),
                            "runs": (state.get("ad_usage") or {}).get("runs", 0) + (1 if writer else 0)}}
        if res["ai"] is None:
            upd["text_source"] = "original" if state.get("text_source") != "edited" else "edited"
            if res["status"].startswith("fallback"):
                upd["notice"] = (state.get("notice", "") + " I kept your original text this time.").strip()
        elif state.get("text_source") != "edited" or state.get("rewrite_requested"):
            upd["text_source"] = "ai"
            upd["edited_text"] = None if state.get("rewrite_requested") else state.get("edited_text")
        return upd
    return write_ad


def shown_text(state) -> dict:
    src = state.get("text_source", "original")
    if src == "edited" and state.get("edited_text"):
        return state["edited_text"]
    if src == "ai" and state.get("ai_text"):
        return state["ai_text"]
    return AW.original_text(state.get("fields", {}))


def preview_card(state) -> dict:
    card = dict(state.get("card") or {})
    text, orig, ai = shown_text(state), AW.original_text(state.get("fields", {})), state.get("ai_text") or {}
    card.update(title=text["title"], description=text["description"],
                original_title=orig["title"], original_description=orig["description"],
                ai_title=ai.get("title"), ai_description=ai.get("description"),
                text_source=state.get("text_source", "original"),
                rewrites_left=AW.MAX_REWRITES - state.get("rewrites", 0))
    return card


def preview(state: SellerState):
    card = preview_card(state)
    options = ["publish", "edit"] + (["use_ai_text"] if state.get("ai_text") else []) + ["keep_original"] + \
              (["rewrite"] if state.get("rewrites", 0) < AW.MAX_REWRITES else [])
    ev = interrupt({"node": "preview",
                    "reply": _prefix(state, "Here's your ad. I polished the wording without changing any facts. "
                                            "Use it, edit it, keep your original text or ask me to rewrite, "
                                            "then click **Publish**." if state.get("ai_text") else
                                     "Here's a preview of your ad. Click **Publish** when you're happy, "
                                     "or tell me what to change."),
                    "ui": {"type": "preview", "card": card, "options": options},
                    "actions": [], "card": card})
    t = ev.get("type")
    if t == "publish":
        return {"decision": "publish", "notice": ""}
    if t == "use_ai_text" and state.get("ai_text"):
        return {"text_source": "ai", "decision": "text_chosen", "notice": "Using the AI-written text."}
    if t == "keep_original":
        return {"text_source": "original", "decision": "text_chosen", "notice": "Keeping your original text."}
    if t == "rewrite":
        if state.get("rewrites", 0) >= AW.MAX_REWRITES:
            return {"decision": "text_chosen", "notice": f"That was the last of {AW.MAX_REWRITES} rewrites."}
        return {"rewrites": state.get("rewrites", 0) + 1, "rewrite_requested": True, "decision": "rewrite",
                "notice": ""}
    if t == "edit" and ev.get("field") in ("title", "description") and ev.get("text") is not None:
        text = T._clean(ev["text"]) if ev["field"] == "title" else str(ev["text"]).strip()
        if T.PHONE_RE.search(text):
            return {"decision": "text_chosen", "notice": "Please don't put phone numbers in the ad text."}
        if ev["field"] == "title" and not (3 <= len(text) <= 120):
            return {"decision": "text_chosen", "notice": "The title should be 3–120 characters."}
        edited = {**shown_text(state), ev["field"]: text[:2000]}
        return {"edited_text": edited, "text_source": "edited", "decision": "text_chosen", "notice": "Saved your edit."}
    if t == "edit" and ev.get("field") in T.SELF_FIELDS:
        f = ev["field"]
        fields = {k: v for k, v in state.get("fields", {}).items() if k != f}
        upd = {"fields": fields, "decision": "edit", "notice": "", "card": None,
               "skipped": [s for s in state.get("skipped", []) if s != f]}
        if f == "photos":
            upd["photos"] = 0
        if f == "contact":
            upd.update(has_phone=False, has_whatsapp=False)
        return upd
    upd = _flag_update(state, ev)
    return {**upd, "decision": "edit"} if upd else {"decision": None, "notice": "Click **Publish** to list your ad, or tell me what to change."}


def publish(state: SellerState):
    # Only reachable via an explicit {"type": "publish"} resume at preview. Django does the actual publish
    # when it sees the "publish_draft" action in the response.
    return {"published": True, "decision": "published"}


# --------------------------------------------------------------------------- web-research agent (ADR §8)
ASK_FREE_TEXT = ("Tell me about what you're selling: what it is, how old, its condition and where you are. "
                 "Any language is fine, e.g. \"Honda Shine hai, 2 saal purani, thode scratches, Mumbai\".")
NOT_UNDERSTOOD = ("Sorry, I couldn't tell what you're selling. Could you say the item and brand, e.g. "
                  "\"Samsung Galaxy S23 phone, 1 year old, Pune\"?")


class Agent:
    """Dependencies of the help-path agent (all injectable for tests)."""

    def __init__(self, llm_json: Callable | None = None, fetch: Callable | None = None,
                 comparables: Callable | None = None, kb: Callable | None = None,
                 store: Callable | None = None):
        from . import web
        self.llm_json = llm_json
        self.fetch = fetch or web.fetch_pages
        self.comparables = comparables or research_mod.search_comparables
        # Market-price KB (ADR 0005 §4). None = disabled (tests); api.get_graph wires the real client.
        self.kb = kb
        self.store = store


def _timed(state, name, start, extra=None):
    t = dict(state.get("timings_ms") or {})
    t[name] = int((time.monotonic() - start) * 1000) + (extra or 0)
    return t


def _bare_km(text):
    import re
    m = re.search(r"(\d+(?:\.\d+)?)\s*(k|thousand|hazar)?\b", text.lower())
    if not m:
        return None
    n = float(m.group(1))
    return int(n * 1000) if m.group(2) else int(n) if n >= 100 else None


def _apply_understood(state, u):
    fields = {**state.get("fields", {}), **AU.to_fields(u)}
    for k in ("km", "year", "defects", "accessories", "model", "has_bill", "warranty_months"):   # richer ad facts
        if u.get(k) not in (None, "", []):
            fields[k] = u[k]
    return {"understood": u, "fields": fields}


def _edit_understood(state, ev, at_decide=False):
    edits = {k: v for k, v in (ev.get("fields") or {}).items() if k in AU.KEYS and k != "confidence"}
    if not edits:
        return {"notice": ""}
    before = dict(state.get("understood") or {})
    u = AU.normalize(AU.merge(before, AU._clean_llm(edits), override=True))
    upd = {**_apply_understood(state, u), "notice": "Updated."}
    if at_decide:
        critical = set(AC.critical_fields(u)) | {"age_months", "year", "condition"}
        if any(before.get(k) != u.get(k) for k in critical):
            upd["decision"] = "retry"
            upd["notice"] = "Updated, let me check the price again."
        else:
            upd["decision"] = None
    return upd


def make_understand_node(agent: Agent):
    def understand(state: SellerState):
        ev = interrupt({"node": "understand", "reply": _prefix(state, ASK_FREE_TEXT),
                        "ui": {"type": "free_text", "field": "free_text"}, "actions": []})
        upd = _flag_update(state, ev)
        if upd:
            return upd
        if ev.get("type") == "edit_understood":
            out = _edit_understood(state, ev)
            return {**out, "free_text": "(edited)"} if out.get("understood") else out
        if ev.get("type") not in ("answer", "message"):
            return {}
        text = T._clean(ev.get("text"))
        if not text:
            return {"notice": ""}
        if T.PHONE_RE.search(text):
            return {"notice": "Please don't type phone numbers in chat. Use the contact form instead."}
        start = time.monotonic()
        u, usage = AU.understand(text, {}, agent.llm_json)
        if not (u.get("brand") or u.get("model") or u.get("category")):
            tries = state.get("understand_tries", 0) + 1
            if tries >= 2:   # fall back to the field-by-field questions
                return {"agent_failed": True, "understand_tries": tries, "notice": "Let's go step by step."}
            return {"understand_tries": tries, "notice": NOT_UNDERSTOOD.split(" Could")[0]}
        return {**_apply_understood(state, u), "free_text": text[:1500], "notice": "",
                "timings_ms": _timed(state, "understand", start)}
    return understand


def _broker_reply(agent: Agent, u: dict, ask: list[str], corrected: bool) -> tuple[str, dict]:
    """Acknowledge + ask. Slots are chosen in Python; the LLM may only re-phrase (ADR 0003 §9)."""
    q, choices = AC.question(ask, u)
    text = f"{AC.ack(u, corrected)} {q}"
    if agent.llm_json is not None:
        try:
            data, _ = agent.llm_json("broker_turn", {"questions": q, "heard": AU.summary(u)})
            r = str((data or {}).get("reply") or "").strip()
            if 10 <= len(r) <= 350 and "?" in r and not T.PHONE_RE.search(r):
                text = r
        except Exception:
            pass
    return text, choices


def needs_clarify(state) -> bool:
    if AC.required_missing(state.get("understood") or {}):
        return True     # make/model for vehicles: never research without them (P0 2026-12-29)
    if state.get("clarify_done") or state.get("clarify_turns", 0) >= AC.MAX_TURNS:
        return False
    return bool(AC.next_slots(state.get("understood") or {}, state.get("unknown_slots"), state.get("clarify_asked")))


def make_clarify_node(agent: Agent):
    def clarify(state: SellerState):
        u = state.get("understood") or {}
        unknown = list(state.get("unknown_slots") or [])
        ask = AC.next_slots(u, unknown, state.get("clarify_asked"))
        if not ask or not needs_clarify(state):
            return {"clarify_done": True}
        reply, choices = _broker_reply(agent, u, ask, bool(state.get("corrected")))
        ack = AC.ack(u, bool(state.get("corrected")))
        ui = {"type": "clarify", "ack": ack, "fields": ask, "choices": choices}
        helped = [f for f in (state.get("help_fields") or []) if f in ask]
        if helped:   # §10.4 help mode: chips + where to look + photo, never a skip
            ui["help"] = {"fields": helped, "chips": {f: AC.choices_for(f, u) for f in helped},
                          "tips": AC.help_tips(helped, u.get("item_type")), "photo": True}
        ev = interrupt({"node": "clarify", "reply": _prefix(state, reply), "ui": ui, "actions": []})
        upd = _flag_update(state, ev)
        if upd:
            return upd
        if ev.get("type") == "edit_understood":
            return _edit_understood(state, ev)
        asked = list(state.get("clarify_asked") or []) + ask   # repeats count asks (AC.MAX_ASKS)
        turns = state.get("clarify_turns", 0) + 1
        if ev.get("type") == "skip":   # "don't know": that field, or every field asked this turn
            f = ev.get("field")
            gone = [f] if isinstance(f, str) and f in ask else ask
            req = AC.required_missing(u)
            if any(g in req for g in gone):
                gone = [g for g in gone if g not in req]
                return {"clarify_asked": asked, "clarify_turns": turns, "notice": AC.help_for([g for g in ask if g in req]),
                        "help_fields": [g for g in ask if g in req], "corrected": False,
                        "unknown_slots": list(dict.fromkeys(unknown + gone))}
            return {"clarify_asked": asked, "clarify_turns": turns, "notice": "", "corrected": False,
                    "unknown_slots": list(dict.fromkeys(unknown + gone))}
        text = T._clean(ev.get("text"))
        if ev.get("type") not in ("answer", "message") or not text:
            return {}
        if T.PHONE_RE.search(text):
            return {"notice": "Please don't type phone numbers in chat."}
        start = time.monotonic()
        new, _ = AU.understand(text, u, agent.llm_json, correction=True)
        if "km" in ask and not new.get("km") and _bare_km(text):
            new["km"] = _bare_km(text)
        for f in ask:                         # bare / chip answers for the per-type required slots
            if f != "model" and not AC.slot_filled(new, f):
                new.update({k: v for k, v in AC.parse_slot(f, text).items() if new.get(k) in (None, "", [])})
        new = AU.normalize(new)
        if "model" in ask and not new.get("model") and not AC.DONT_KNOW_RE.search(text) \
                and not AC.STOP_RE.search(text):
            # a short bare answer ("Shine") is the model; longer text without one stays unknown
            words = [w for w in text.split() if not any(c.isdigit() for c in w)]
            if 0 < len(words) <= 3 and not (new.get("brand") and " ".join(words).lower() == str(new["brand"]).lower()):
                new["model"] = " ".join(words).title()[:40]
        dk = AC.dont_know_fields(text, ask, new)
        req = AC.required_missing(new)
        help_notice = AC.help_for([f for f in dk if f in req]) if any(f in req for f in dk) else ""
        unknown += [f for f in dk if f not in req]
        corrected = any(u.get(k) not in (None, "", []) and new.get(k) != u.get(k)
                        for k in ("model", "year", "age_months", "km", "condition", "city", "storage"))
        return {**_apply_understood(state, new), "clarify_asked": asked, "clarify_turns": turns, "notice": help_notice,
                "help_fields": [f for f in dk if f in req], "details_confirmed": False,
                "unknown_slots": list(dict.fromkeys(unknown)), "corrected": corrected,
                "clarify_done": AC.is_stop(text, any(new.get(k) not in (None, "", []) and new.get(k) != u.get(k)
                                                     for k in new)),
                "timings_ms": _timed(state, "clarify_understand", start)}
    return clarify


def confirm_details(state: SellerState):
    """ADR 0003 §10.5: show the collected details; research starts only after the seller confirms."""
    u = state.get("understood") or {}
    card = AS.summary_card(u)
    ev = interrupt({"node": "confirm_details", "reply": _prefix(state, "Here's what I have. Is this right?"),
                    "ui": card, "actions": []})
    upd = _flag_update(state, ev)
    if upd:
        return upd
    if ev.get("type") == "edit_understood":
        return {**_edit_understood(state, ev), "details_confirmed": False, "clarify_done": False}
    if ev.get("type") in ("confirm_details", "confirm"):
        if AS.missing_required(u):
            return {"notice": "A few details are still missing."}
        return {"details_confirmed": True, "notice": ""}
    return {}


def route_confirm(state) -> str:
    if needs_clarify(state):
        return "clarify"
    return "agent_research" if AS.ready_for_research(state.get("understood") or {}, bool(state.get("details_confirmed"))) \
        else "confirm_details"


def make_agent_research_node(agent: Agent):
    def agent_research(state: SellerState):
        """Reserve an attempt (Django enforces the cap), then hand over to plan_queries."""
        if state.get("research_attempts", 0) >= MAX_RESEARCH_ATTEMPTS:
            return {"path": "self", "decision": "give_up", "notice": EXHAUSTED_MSG}
        ev = interrupt({"node": "research", "reply": _prefix(state, "Thanks! Let me search the web for prices…"),
                        "ui": {"type": "loading"}, "actions": ["reserve_research_attempt"],
                        "event": {"type": "research"}, "understood": state.get("understood")})
        if ev.get("type") == "research_exhausted":
            return {"research_attempts": MAX_RESEARCH_ATTEMPTS, "path": "self", "decision": "give_up",
                    "notice": EXHAUSTED_MSG}
        if ev.get("type") not in ("research", "run_research"):
            return _flag_update(state, ev) or {}
        keep = {k: v for k, v in (state.get("timings_ms") or {}).items() if k in ("understand", "clarify_understand")}
        first = not state.get("query_history")
        upd = {"decision": "reserved", "research_runs": state.get("research_runs", 0) + 1,
               "timings_ms": keep if first else {}}
        extra = state.get("extra_details") or []
        if len(extra) > state.get("extra_merged", 0):   # retry text ("it's the 125cc one") refines understanding
            u = state.get("understood") or {}
            for text in extra[state.get("extra_merged", 0):]:
                u, _ = AU.understand(text, u, agent.llm_json)
            upd.update({**_apply_understood(state, u), "extra_merged": len(extra)})
        return upd
    return agent_research


def make_kb_node(agent: Agent):
    def kb_lookup(state: SellerState):
        """ADR 0005 §4: our market data first; retries (run ≥ 2) always go to the web."""
        start = time.monotonic()
        u = state.get("understood") or {}
        rows = []
        if agent.kb is not None and state.get("research_runs", 1) < 2:
            try:
                rows = agent.kb(u) or []
            except Exception:   # never crash the turn: the web path takes over
                rows = []
        used, new = MK.to_points(rows)
        return {"kb_prices": used, "kb_new_prices": new, "kb_enough": MK.enough(used, u),
                "timings_ms": _timed(state, "kb_lookup", start)}
    return kb_lookup


def make_plan_node(agent: Agent):
    def plan_queries(state: SellerState):
        start = time.monotonic()
        qs, domains, usage = AP.plan(state.get("understood") or {}, state.get("research_runs", 1),
                                     state.get("query_history"), agent.llm_json)
        return {"queries": qs, "query_domains": domains,
                "query_history": list(state.get("query_history") or []) + [qs],
                "timings_ms": _timed(state, "plan_queries", start)}
    return plan_queries


def make_web_node(agent: Agent):
    def web_research(state: SellerState):
        start = time.monotonic()
        try:
            res = agent.fetch(state.get("queries") or [], state.get("query_domains"))
            pages, missing, usage = res.pages, res.missing, res.usage
        except Exception as exc:   # never crash the turn
            pages, missing, usage = [], ["web search failed, please retry"], {"errors": [type(exc).__name__]}
        return {"pages": pages, "web_missing": missing, "web_usage": usage,
                "timings_ms": _timed(state, "web_research", start)}
    return web_research


def make_extract_node(agent: Agent):
    def extract_prices(state: SellerState):
        start = time.monotonic()
        used, new, usage = AE.extract_prices(state.get("pages") or [], state.get("understood") or {}, agent.llm_json)
        return {"web_prices": used, "new_prices": new, "pages": [],
                "web_usage": {**(state.get("web_usage") or {}), "extract": usage},
                "timings_ms": _timed(state, "extract_prices", start)}
    return extract_prices


def make_combine_node(agent: Agent):
    def combine(state: SellerState):
        start = time.monotonic()
        u = state.get("understood") or {}
        try:
            raw = agent.comparables(" ".join(filter(None, [u.get("brand"), AU.title_of(u)])))
        except Exception:
            raw = []
        web_used, web_new = state.get("web_prices") or [], state.get("new_prices") or []
        kb_used, kb_new = state.get("kb_prices") or [], state.get("kb_new_prices") or []
        if state.get("kb_enough"):
            path, missing = "kb", []
        elif web_used:
            path, missing = ("mixed" if kb_used else "web"), state.get("web_missing")
        elif kb_used:   # web failed or found nothing: use what our market data has, flagged low
            path, missing = "kb", state.get("web_missing")
        else:
            path, missing = "web", state.get("web_missing")
        est = AX.combine(web_used + kb_used, web_new + kb_new, AX.listing_points(raw, u), u, missing)
        est["research_path"] = path
        if path == "kb" and not state.get("kb_enough") and est.get("suggested") is not None:
            est["confidence"] = "low"
        if agent.store is not None and (web_used or web_new):
            try:
                agent.store(MK.rows_for_writeback(web_used + web_new, u))
            except Exception:
                pass
        timings = _timed(state, "combine", start)
        timings["total"] = sum(v for k, v in timings.items() if k != "total")
        wu = state.get("web_usage") or {}
        est["usage"] = {"timings_ms": timings, "tavily_credits": wu.get("tavily_credits", 0),
                        "queries": state.get("queries") if path != "kb" or not state.get("kb_enough") else [],
                        "research_path": path, "kb_rows": len(kb_used) + len(kb_new), "web_skipped": None, "attempt": state.get("research_runs", 1),
                        "web": {k: v for k, v in wu.items() if k not in ("timings_ms", "queries")}}
        prev = state.get("last_research")
        base = {"last_research": est, "decision": "researched", "timings_ms": timings, "web_prices": [],
                "new_prices": [], "kb_prices": [], "kb_new_prices": [], "kb_enough": False}
        if prev and _fingerprint(prev) == _fingerprint(est):
            return {**base, "notice": NOTHING_NEW_MSG}
        return {**base, "research_attempts": state.get("research_attempts", 0) + 1, "notice": ""}
    return combine


def agent_proposal(est: dict, options: list[str], left: int) -> dict:
    if est.get("suggested") is None:
        text = "I couldn't price it reliably yet: " + "; ".join(est.get("missing") or ["no prices found"]) + "."
        if left > 0:
            text += " You can retry (I'll search differently) or set your own price."
        opts = [o for o in options if o != "approve"]
    else:
        lines = [f"**Suggested price: {T.format_inr(est['suggested'])}**",
                 f"Range: {T.format_inr(est['low'])} – {T.format_inr(est['high'])} (confidence: {est['confidence']})"]
        lines += [f"- {r}" for r in est.get("reasons", [])]
        if est.get("missing"):
            lines.append("Note: " + "; ".join(est["missing"]) + ".")
        text, opts = "\n".join(lines), options
    ui = {"type": "price_proposal", "low": est.get("low"), "suggested": est.get("suggested"), "high": est.get("high"),
          "currency": "INR", "confidence": est.get("confidence"), "reasons": est.get("reasons", []),
          "sources": est.get("sources", []), "missing": est.get("missing", []),
          "research_path": est.get("research_path"), "options": opts, "attempts_left": left}
    return {"text": text, "ui": ui, "usage": {"research": est.get("usage", {}), "llm": "none"}}


def route_understand(state) -> str:
    if state.get("agent_failed"):
        return "collect_details"
    if not state.get("free_text"):
        return "understand"
    if needs_clarify(state):
        return "clarify"
    return route_confirm(state)


def route_clarify(state) -> str:
    return "clarify" if needs_clarify(state) else route_confirm(state)


def route_agent_research(state) -> str:
    d = state.get("decision")
    return "kb_lookup" if d == "reserved" else "collect_details" if d == "give_up" else "agent_research"


def route_kb(state) -> str:
    return "combine" if state.get("kb_enough") else "plan_queries"


# --------------------------------------------------------------------------- edges
def route_choose(state, agent=False) -> str:
    if agent and state.get("path") == "help":
        return "understand"
    return "collect_details" if state.get("path") else "choose_path"


def route_collect(state) -> str:
    if state.get("pending_field") == "details" or next_missing(state):
        return "collect_details"
    if state.get("path") == "help" and "price" not in state.get("fields", {}):
        return "research"
    return "ad_builder"


def route_research(state) -> str:
    d = state.get("decision")
    if d == "researched":
        return "propose"
    if d == "give_up":
        return "collect_details"
    return "research"


def route_decide(state, agent=False) -> str:
    d = state.get("decision")
    if d in ("approve", "reject_self", "give_up"):
        return "collect_details"
    if d == "retry" and agent and state.get("understood") is not None:
        return "agent_research"
    if d == "retry":
        return "collect_details" if state.get("pending_field") == "details" else "research"
    return "decide"


def route_ad(state) -> str:
    return "write_ad" if state.get("card") else "collect_details"


def route_preview(state) -> str:
    d = state.get("decision")
    if d == "publish":
        return "publish"
    if d == "edit":
        return "collect_details" if next_missing(state) else "ad_builder"
    if d == "rewrite":
        return "write_ad"
    return "preview"


def build_graph(checkpointer=None, *, research_fn: Callable | None = None, llm: Callable | None = None,
                writer: Callable | None = None, agent: Agent | None = None):
    """agent=None keeps the field-by-field help path (tests, fallback); with an Agent the help path is the
    web-research agent (ADR 0003 §8)."""
    g = StateGraph(SellerState)
    on = agent is not None
    g.add_node("choose_path", choose_path)
    g.add_node("collect_details", collect_details)
    g.add_node("research", make_research_node(research_fn or (lambda d, attempt=1: research_mod.research(d, attempt=attempt))))
    g.add_node("propose", make_propose_node(llm))
    g.add_node("decide", decide)
    g.add_node("ad_builder", ad_builder)
    g.add_node("write_ad", make_write_ad_node(writer))
    g.add_node("preview", preview)
    g.add_node("publish", publish)
    g.add_edge(START, "choose_path")
    g.add_conditional_edges("choose_path", lambda s: route_choose(s, on),
                            ["choose_path", "collect_details"] + (["understand"] if on else []))
    g.add_conditional_edges("collect_details", route_collect, ["collect_details", "research", "ad_builder"])
    g.add_conditional_edges("research", route_research, ["research", "propose", "collect_details"])
    g.add_edge("propose", "decide")
    g.add_conditional_edges("decide", lambda s: route_decide(s, on),
                            ["decide", "collect_details", "research"] + (["agent_research"] if on else []))
    g.add_conditional_edges("ad_builder", route_ad, ["write_ad", "collect_details"])
    g.add_edge("write_ad", "preview")
    g.add_conditional_edges("preview", route_preview, ["preview", "publish", "collect_details", "ad_builder", "write_ad"])
    g.add_edge("publish", END)
    if on:
        g.add_node("understand", make_understand_node(agent))
        g.add_node("clarify", make_clarify_node(agent))
        g.add_node("confirm_details", confirm_details)
        g.add_node("agent_research", make_agent_research_node(agent))
        g.add_node("kb_lookup", make_kb_node(agent))
        g.add_node("plan_queries", make_plan_node(agent))
        g.add_node("web_research", make_web_node(agent))
        g.add_node("extract_prices", make_extract_node(agent))
        g.add_node("combine", make_combine_node(agent))
        g.add_conditional_edges("understand", route_understand,
                                ["understand", "clarify", "confirm_details", "agent_research", "collect_details"])
        g.add_conditional_edges("clarify", route_clarify, ["clarify", "confirm_details", "agent_research"])
        g.add_conditional_edges("confirm_details", route_confirm, ["clarify", "confirm_details", "agent_research"])
        g.add_conditional_edges("agent_research", route_agent_research,
                                ["agent_research", "kb_lookup", "collect_details"])
        g.add_conditional_edges("kb_lookup", route_kb, ["combine", "plan_queries"])
        g.add_edge("plan_queries", "web_research")
        g.add_edge("web_research", "extract_prices")
        g.add_edge("extract_prices", "combine")
        g.add_edge("combine", "propose")
    return g.compile(checkpointer=checkpointer)


# --------------------------------------------------------------------------- runner
def thread_config(draft_id) -> dict:
    return {"configurable": {"thread_id": f"seller:{draft_id}"}}


def run_step(graph, draft_id, event: dict, flags: dict | None = None) -> dict:
    """Map one Django event onto graph.invoke (new thread) or Command(resume=event)."""
    config = thread_config(draft_id)
    snap = graph.get_state(config)
    if not snap.values:  # new thread: run to the first interrupt (choose_path)
        graph.invoke(initial_state(), config)
        snap = graph.get_state(config)
        if event.get("type") not in ("choose",):
            return snapshot_response(snap)
    if not snap.next:  # finished (published)
        return snapshot_response(snap)
    cmd = Command(resume=event, update=flags) if flags else Command(resume=event)
    graph.invoke(cmd, config)
    return snapshot_response(graph.get_state(config))


def snapshot_response(snap) -> dict:
    values = dict(snap.values or {})
    payload = None
    for task in snap.tasks or ():
        if task.interrupts:
            payload = task.interrupts[0].value
            break
    # free_text/pages/raw prices stay in the checkpoint only (privacy + agent_state size)
    state = {k: v for k, v in values.items() if k not in ("proposal", "notice", "free_text", "pages", "web_prices", "kb_prices", "kb_new_prices",
                                                          "new_prices")}
    if state.get("fields") is not None:  # Django #146 reads the ad text from state.fields
        ai = values.get("ai_text") or {}
        state["fields"] = {**state["fields"], "ai_title": ai.get("title"), "ai_description": ai.get("description"),
                           "text_source": values.get("text_source", "original")}
    if payload is None:  # graph ended
        if values.get("published"):
            return {"state": {**state, "node": "published"}, "reply": "Your ad is being published.",
                    "ui": {"type": "published"}, "actions": ["publish_draft"], "usage": {},
                    "ad_text": ad_text(values)}
        return {"state": {**state, "node": "done"}, "reply": "", "ui": {}, "actions": [], "usage": {}}
    out = {"state": {**state, "node": payload["node"], "pending_field": payload.get("field") or values.get("pending_field")},
           "reply": payload["reply"], "ui": payload.get("ui", {}), "actions": list(payload.get("actions", [])),
           "usage": dict(payload.get("usage", {}))}
    if payload.get("event"):
        out["event"] = payload["event"]
    if not isinstance(out["ui"], dict):
        out["ui"] = {}
    if out["ui"].get("type") in ("proposal", "price_proposal"):
        out["proposal"] = {k: v for k, v in out["ui"].items() if k != "type"}
    if values.get("understood") is not None:   # ADR §8.7: top-level for the "Here's what I understood" card
        out["understood"] = values["understood"]
    if out["ui"].get("type") == "preview":
        out["card"] = out["ui"]["card"]
        out["usage"]["write_ad"] = {"status": values.get("ad_status", "none"), **(values.get("ad_usage") or {})}
    out["ad_text"] = ad_text(values)
    return out


def ad_text(values) -> dict:
    """What Django stores on the draft: ai_title/ai_description/text_source (+ the text to publish)."""
    ai = values.get("ai_text") or {}
    shown = shown_text(values) if values.get("fields") else {"title": "", "description": ""}
    return {"ai_title": ai.get("title"), "ai_description": ai.get("description"),
            "text_source": values.get("text_source", "original"),
            "publish_title": shown["title"], "publish_description": shown["description"],
            "status": values.get("ad_status", "none")}


# --------------------------------------------------------------------------- checkpointer
def make_checkpointer(url: str | None = None):
    """Postgres checkpointer on our DB (schema ``langgraph``); in-memory only when no URL is set (dev/tests)."""
    url = url or os.getenv("SELLER_CHECKPOINT_DB_URL") or os.getenv("DATABASE_URL")
    if not url:
        from langgraph.checkpoint.memory import InMemorySaver
        log.warning("seller checkpointer: no DATABASE_URL, using in-memory (state is lost on restart)")
        return InMemorySaver(), None
    import psycopg
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    schema = os.getenv("SELLER_CHECKPOINT_SCHEMA", "langgraph")
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
    pool = ConnectionPool(url, min_size=1, max_size=int(os.getenv("SELLER_CHECKPOINT_POOL", "4")), open=True,
                          kwargs={"autocommit": True, "prepare_threshold": None, "row_factory": dict_row,
                                  "options": f"-c search_path={schema}"})
    saver = PostgresSaver(pool)
    saver.setup()  # idempotent migrations
    return saver, pool

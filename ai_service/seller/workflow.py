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
from typing import Any, Callable, Literal, Optional, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from . import ad_writer as AW
from . import research as research_mod
from . import tools as T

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
    return _flag_update(state, ev) or {}


def ad_builder(state: SellerState):
    res = T.build_ad(state.get("fields", {}), photos=state.get("photos", 0), has_phone=state.get("has_phone", False),
                     has_whatsapp=state.get("has_whatsapp", False))
    return {"card": res["card"] if res["ok"] else None, "missing_fields": res["errors"]}


def make_write_ad_node(writer: Callable | None):
    def write_ad(state: SellerState):
        """Polish title/description for BOTH paths. No interrupt; regenerates only when facts change or on rewrite."""
        fields, photos = state.get("fields", {}), state.get("photos", 0)
        key = AW.facts_key(AW.ad_facts(fields, photos))
        if state.get("ad_facts_key") == key and not state.get("rewrite_requested"):
            return {}
        res = AW.write_ad(fields, photos, writer)
        upd = {"ai_text": res["ai"], "ad_status": res["status"], "ad_facts_key": key, "rewrite_requested": False,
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


# --------------------------------------------------------------------------- edges
def route_choose(state) -> str:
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


def route_decide(state) -> str:
    d = state.get("decision")
    if d in ("approve", "reject_self", "give_up"):
        return "collect_details"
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
                writer: Callable | None = None):
    g = StateGraph(SellerState)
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
    g.add_conditional_edges("choose_path", route_choose, ["choose_path", "collect_details"])
    g.add_conditional_edges("collect_details", route_collect, ["collect_details", "research", "ad_builder"])
    g.add_conditional_edges("research", route_research, ["research", "propose", "collect_details"])
    g.add_edge("propose", "decide")
    g.add_conditional_edges("decide", route_decide, ["decide", "collect_details", "research"])
    g.add_conditional_edges("ad_builder", route_ad, ["write_ad", "collect_details"])
    g.add_edge("write_ad", "preview")
    g.add_conditional_edges("preview", route_preview, ["preview", "publish", "collect_details", "ad_builder", "write_ad"])
    g.add_edge("publish", END)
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
    state = {k: v for k, v in values.items() if k not in ("proposal", "notice")}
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
    if out["ui"].get("type") == "proposal":
        out["proposal"] = {k: v for k, v in out["ui"].items() if k != "type"}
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

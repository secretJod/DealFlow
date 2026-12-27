"""Buyer deal agent graph (ADR 0006 §3): intake → listing_search → pricing → deal_ranker → deals (interrupt).

Thread ``buyer:<session_id>``; every user turn is a ``Command(resume=event)``. Refine re-runs search + ranking
without new questions. Listings come only from listing_search; the ranker drops any other id.
"""
from __future__ import annotations

import re
import statistics
import time
from typing import Callable, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from . import intake as I
from . import ranker, tools

OPENING = ("Hi! I'm your DealFlow buying assistant 🙂 What are you looking for, and what's your budget? "
           "(e.g. “Honda Shine under 50k in Pune”)")
REFINE_CHIPS = ["Cheaper", "Closer", "Newer", "Any condition"]


class BuyerState(TypedDict, total=False):
    user_id: int
    slots: dict
    unknown: list
    asked: list
    turns: int
    candidates: list
    estimates: dict
    market_refs: list
    ranked: list
    refinements: list
    saved_ids: list
    notice: str
    timings_ms: dict
    kb_rows: int
    pending: dict
    last_text: str
    intake_usage: dict
    web_ref_key: str
    web_refs: list
    web_credits: int


def _t(state, name, start):
    return {**(state.get("timings_ms") or {}), name: int((time.monotonic() - start) * 1000)}


# ------------------------------------------------------------------ intake
def _clarify_payload(state, qs, phrased: str | None = None):
    slots = state.get("slots") or {}
    first = not state.get("turns") and not I.has_what(slots) and not slots.get("budget_max")
    if first:
        reply = OPENING
    else:
        heard = I.ack(slots)
        reply = phrased or " ".join(x for x in (heard, " ".join(I.QUESTIONS[q] for q in qs)) if x)
    return {"node": "intake", "reply": reply,
            "ui": {"type": "buyer_clarify", "ack": I.ack(slots), "fields": qs,
                   "choices": {q: I.CHOICES[q] for q in qs if q in I.CHOICES}, "slots": slots}}


def make_ask_node(phraser: Callable | None):
    """Prepare the next question (and its LLM phrasing) BEFORE the interrupt, so a resume never re-calls the LLM."""
    def intake_ask(state: BuyerState):
        slots, unknown = state.get("slots") or {}, state.get("unknown") or []
        if not I.missing_critical(slots, unknown) or (state.get("turns") or 0) >= I.MAX_TURNS:
            return {"pending": {}}
        qs = I.next_questions(slots, unknown, state.get("asked") or [])
        start = time.monotonic()
        phrased, usage = None, {"provider": "rules"}
        first = not state.get("turns") and not I.has_what(slots) and not slots.get("budget_max")
        if phraser and not first:
            phrased, usage = phraser(I.ack(slots), [I.QUESTIONS[q] for q in qs], state.get("last_text") or "")
        out = {"pending": {"qs": qs, "reply": phrased}, "intake_usage": usage}
        if phraser and not first:
            out["timings_ms"] = _t(state, "intake_llm", start)
        return out
    return intake_ask


def route_ask(state) -> str:
    return "intake" if (state.get("pending") or {}).get("qs") else "listing_search"


def intake_node(state: BuyerState):
    slots = dict(state.get("slots") or {})
    unknown = list(state.get("unknown") or [])
    asked = list(state.get("asked") or [])
    turns = state.get("turns") or 0
    pending = state.get("pending") or {}
    qs = pending.get("qs") or I.next_questions(slots, unknown, asked)
    ev = interrupt(_clarify_payload(state, qs, pending.get("reply"))) or {}
    start = time.monotonic()
    kind = ev.get("type")
    if kind == "skip":
        f = ev.get("field")
        unknown += [f] if f in qs else qs
    elif isinstance(ev.get("text"), str):
        text = ev["text"]
        new = I.extract(text, asked=qs)
        if I.is_stop(text, bool(new)):
            unknown += I.missing_critical(I.merge(slots, new), unknown)
        elif I.dont_know(text) and not new:
            unknown += qs
        slots = I.merge(slots, new)
    return {"slots": slots, "unknown": list(dict.fromkeys(unknown)), "asked": list(dict.fromkeys(asked + qs)),
            "turns": turns + 1, "timings_ms": _t(state, "intake", start),
            "last_text": ev.get("text") if isinstance(ev.get("text"), str) else state.get("last_text")}


# ------------------------------------------------------------------ tools
def make_search_node(search_fn: Callable):
    def listing_search(state: BuyerState):
        start = time.monotonic()
        cands = search_fn(state.get("slots") or {}, state.get("user_id"))
        return {"candidates": cands, "timings_ms": _t(state, "listing_search", start)}
    return listing_search


def make_pricing_node(kb_fn: Callable, web_fn: Callable | None = None):
    def pricing(state: BuyerState):
        start = time.monotonic()
        slots = state.get("slots") or {}
        cands = state.get("candidates") or []
        rows = tools.kb_rows(slots, kb=kb_fn) if kb_fn else []
        refs = tools.market_refs(rows) if len(cands) < tools.MIN_BUYABLE else []
        out = {"estimates": {str(k): v for k, v in tools.estimates(cands, rows).items()}, "kb_rows": len(rows),
               "web_credits": 0}
        if len(cands) < tools.MIN_BUYABLE and not rows and web_fn:
            key = tools.web_key(slots)
            if state.get("web_ref_key") == key:      # same item already searched on this thread: no new credits
                refs = state.get("web_refs") or []
            else:
                refs, wu = web_fn(slots)
                out.update({"web_ref_key": key, "web_refs": refs, "web_credits": wu.get("tavily_credits", 0)})
        out.update({"market_refs": refs, "timings_ms": _t(state, "pricing", start)})
        return out
    return pricing


def deal_ranker(state: BuyerState):
    start = time.monotonic()
    cands = state.get("candidates") or []
    est = {int(k): v for k, v in (state.get("estimates") or {}).items()}
    ranked = ranker.only_from(ranker.rank(cands, est, city=(state.get("slots") or {}).get("city")), cands)
    return {"ranked": ranked, "timings_ms": _t(state, "deal_ranker", start)}


# ------------------------------------------------------------------ deals + refine
def _deals_payload(state):
    slots = state.get("slots") or {}
    ranked, refs = state.get("ranked") or [], state.get("market_refs") or []
    what = I.describe(slots) if I.has_what(slots) else "that"
    if ranked:
        top = ranked[0]
        reply = (f"I found {len(ranked)} option{'s' if len(ranked) != 1 else ''} for {what}. "
                 f"Best deal: {top['title']} at ₹{top['price']:,} ({top['reasons'][0].lower()}).")
        ui_type = "deals"
    elif refs:
        reply = (f"No {what} listed here right now within your filters. Here's what the market looks like "
                 "(for reference only, not for sale here). Try a higher budget or another city.")
        ui_type = "market_reference"
    else:
        reply = f"I couldn't find any {what} listed here within your filters yet. Try a higher budget or another city."
        ui_type = "empty"
    if state.get("notice"):
        reply = f"{state['notice']} {reply}"
    return {"node": "deals", "reply": reply,
            "ui": {"type": ui_type, "ack": I.ack(slots), "deals": ranked, "market_refs": refs,
                   "choices": REFINE_CHIPS + ([f"Only {slots['city']}"] if slots.get("city") else []),
                   "slots": slots}}


def apply_refine(text: str, slots: dict, ranked: list[dict]) -> tuple[dict, str | None]:
    t = (text or "").lower()
    new = I.extract(text)
    notice = None
    if re.search(r"cheap|sasta|kam (price|daam)|less expensive|lower price", t) and "budget_max" not in new:
        prices = [d["price"] for d in ranked]
        base = int(statistics.median(prices)) if prices else slots.get("budget_max")
        if base:
            cap = int(min(slots.get("budget_max") or base, base) * 0.9)
            new["budget_max"] = cap
            notice = f"Looking under ₹{cap:,}."
    if re.search(r"newer|latest|naya|better condition", t) and "condition_min" not in new:
        order = ["poor", "fair", "good", "like_new", "new"]
        cur = slots.get("condition_min")
        new["condition_min"] = order[min(order.index(cur) + 1, 4)] if cur in order else "like_new"
    if re.search(r"any condition|condition doesn'?t matter", t):
        new["condition_min"] = None
    if re.search(r"closer|nearby|paas|near me", t) and not new.get("city") and not slots.get("city"):
        notice = "Tell me your city and I'll show only listings there."
    return I.merge(slots, new), notice


def deals_node(state: BuyerState):
    ev = interrupt(_deals_payload(state)) or {}
    kind = ev.get("type")
    if kind in ("refine", "answer") and isinstance(ev.get("text"), str):
        slots, notice = apply_refine(ev["text"], state.get("slots") or {}, state.get("ranked") or [])
        return {"slots": slots, "notice": notice, "refinements": (state.get("refinements") or []) + [ev["text"][:80]],
                "_rerun": True}
    return {"notice": None, "_rerun": False}


def route_deals(state) -> str:
    return "listing_search" if state.get("_rerun") else "deals"


class _State(BuyerState, total=False):
    _rerun: bool


def build_graph(checkpointer=None, *, search_fn: Callable | None = None, kb_fn: Callable | None = None,
                web_fn: Callable | None = None, phraser: Callable | None = None):
    g = StateGraph(_State)
    g.add_node("intake_ask", make_ask_node(phraser))
    g.add_node("intake", intake_node)
    g.add_node("listing_search", make_search_node(search_fn or tools.listing_search))
    g.add_node("pricing", make_pricing_node(kb_fn, web_fn))
    g.add_node("deal_ranker", deal_ranker)
    g.add_node("deals", deals_node)
    g.add_edge(START, "intake_ask")
    g.add_conditional_edges("intake_ask", route_ask, ["intake", "listing_search"])
    g.add_edge("intake", "intake_ask")
    g.add_edge("listing_search", "pricing")
    g.add_edge("pricing", "deal_ranker")
    g.add_edge("deal_ranker", "deals")
    g.add_conditional_edges("deals", route_deals, ["deals", "listing_search"])
    return g.compile(checkpointer=checkpointer)


# ------------------------------------------------------------------ runner
def thread_config(session_id) -> dict:
    return {"configurable": {"thread_id": f"buyer:{session_id}"}}


AGENT_OF = {"intake": "intake", "intake_llm": "intake", "listing_search": "listing_search", "pricing": "pricing", "deal_ranker": "deal_ranker"}


def run_step(graph, session_id, event: dict, update: dict | None = None) -> dict:
    config = thread_config(session_id)
    snap = graph.get_state(config)
    if not snap.values:
        graph.invoke({"user_id": (update or {}).get("user_id"), "slots": {}, "turns": 0,
                      "saved_ids": (update or {}).get("saved_ids") or [], "timings_ms": {}}, config)
        if event.get("type") == "start" or not event.get("text") and event.get("type") not in ("skip",):
            return snapshot_response(graph.get_state(config))
    upd = dict(update or {})
    upd["timings_ms"] = {}
    upd["web_credits"] = 0
    graph.invoke(Command(resume=event, update=upd), config)
    return snapshot_response(graph.get_state(config))


def snapshot_response(snap) -> dict:
    v = dict(snap.values or {})
    payload = next((t.interrupts[0].value for t in (snap.tasks or ()) if t.interrupts), None) or \
        {"node": "done", "reply": "", "ui": {}}
    ranked = v.get("ranked") or []
    state = {"node": payload["node"], "slots": v.get("slots") or {}, "unknown": v.get("unknown") or [],
             "turns": v.get("turns") or 0,
             "buyer": {"candidate_ids": [c["listing_id"] for c in v.get("candidates") or []],
                       "ranked_ids": [d["listing_id"] for d in ranked], "saved_ids": v.get("saved_ids") or [],
                       "refinements": v.get("refinements") or [], "market_refs": len(v.get("market_refs") or [])}}
    timings: dict = {}
    for k, ms in (v.get("timings_ms") or {}).items():
        timings[AGENT_OF.get(k, k)] = timings.get(AGENT_OF.get(k, k), 0) + ms
    iu = v.get("intake_usage") or {}
    tokens = sum(x or 0 for x in (iu.get("prompt_tokens"), iu.get("completion_tokens")))
    return {"state": state, "reply": payload["reply"], "ui": payload.get("ui") or {}, "notice": v.get("notice"),
            "usage": {"timings_ms": timings, "provider": {"intake": iu.get("provider", "rules")},
                      "tokens": {"intake": tokens}, "intake_llm": {k: iu[k] for k in ("model", "rejected", "error") if k in iu}, "kb_rows": v.get("kb_rows", 0),
                      "tavily_credits": v.get("web_credits", 0)}}

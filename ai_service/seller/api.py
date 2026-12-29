"""POST /v2/seller/step: internal endpoint behind Django's /api/seller/step proxy (#107, #108).

Same request/response contract as before; each call is one LangGraph invoke/resume on the thread
``seller:<draft_id>`` (state persisted by the Postgres checkpointer).
"""
import logging
import os
import threading
import time
import uuid

from flask import Blueprint, jsonify, request

from . import ad_writer, llm, workflow

bp = Blueprint("seller", __name__)
log = logging.getLogger("seller")

_graph = None
_lock = threading.Lock()


def get_graph():
    global _graph
    if _graph is None:
        with _lock:
            if _graph is None:
                saver, _pool = workflow.make_checkpointer()
                has_llm = bool(os.getenv("GROQ_API_KEY"))
                agent = None
                if os.getenv("SELLER_RESEARCH_AGENT", "1") != "0":   # ADR 0003 §8 (client requirement 2026-12-27)
                    from .agent.llm import groq_json
                    from . import market
                    kb_on = os.getenv("SELLER_MARKET_KB", "1") != "0"   # ADR 0005 §4
                    agent = workflow.Agent(llm_json=groq_json if has_llm else None,
                                           kb=market.lookup if kb_on else None,
                                           store=market.write_back if kb_on else None)
                _graph = workflow.build_graph(
                    saver, llm=llm.groq_proposal if has_llm else None,
                    writer=ad_writer.groq_writer if has_llm else None, agent=agent)
    return _graph


_supervisor = None


def get_supervisor():
    """ADR 0006: every step goes through the supervisor (moderation, then the mode's agent graph)."""
    global _supervisor
    if _supervisor is None:
        from multiagent.supervisor import Supervisor
        _supervisor = Supervisor(
            {"sell": lambda key, ev, flags: workflow.run_step(get_graph(), key, ev, flags)},
            current={"sell": lambda key: workflow.snapshot_response(get_graph().get_state(workflow.thread_config(key)))})
    return _supervisor


def set_graph(graph):
    """Tests: inject a graph (e.g. with mocked research/LLM and an in-memory checkpointer)."""
    global _graph
    _graph = graph


def _error(code, message, http, rid):
    return jsonify({"error": {"code": code, "message": message, "request_id": rid}}), http


def _flags_from_django(state):
    """Django mirrors has_phone/has_whatsapp/has_photo in state.fields: apply them as a state update."""
    f = (state or {}).get("fields") or {}
    flags = {}
    if "has_phone" in f:
        flags["has_phone"] = bool(f["has_phone"])
    if "has_whatsapp" in f:
        flags["has_whatsapp"] = bool(f["has_whatsapp"])
    if "has_photo" in f:
        flags["photos"] = 1 if f["has_photo"] else 0
    return flags or None


@bp.route("/v2/seller/step", methods=["POST"])
def seller_step():
    rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex
    token = os.getenv("INTERNAL_API_TOKEN")
    if token and request.headers.get("Authorization") != f"Bearer {token}":
        return _error("unauthorized", "invalid internal token", 401, rid)
    body = request.get_json(silent=True) or {}
    event = body.get("event")
    if not isinstance(event, dict) or not event.get("type"):
        return _error("bad_request", "event.type is required", 400, rid)
    draft_id = body.get("draft_id")
    if draft_id in (None, ""):
        return _error("bad_request", "draft_id is required (thread id)", 400, rid)
    if event["type"] == "run_research":
        event = {**event, "type": "research"}
    # Privacy guard (ADR 0003 §6): never let a phone NUMBER reach the graph. Booleans are kept:
    # contact_saved{phone: true} is how the UI says the contact form was saved (bug C, contact loop).
    event = {k: v for k, v in event.items() if k not in ("phone", "whatsapp") or isinstance(v, bool)}
    start = time.monotonic()
    try:
        out = get_supervisor().step("sell", draft_id, event, _flags_from_django(body.get("state")),
                                    user_id=body.get("user_id") if isinstance(body.get("user_id"), int) else None)
    except Exception:
        log.exception("seller_step failed rid=%s draft=%s", rid, draft_id)
        return _error("seller_unavailable", "The selling assistant is temporarily unavailable.", 503, rid)
    out["usage"]["total_ms"] = int((time.monotonic() - start) * 1000)
    out["request_id"] = rid
    log.info("seller_step rid=%s draft=%s node=%s event=%s usage=%s", rid, draft_id, out["state"].get("node"),
             event["type"], out["usage"])
    return jsonify(out)

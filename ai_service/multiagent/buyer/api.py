"""POST /v2/buyer/step: internal endpoint behind Django's /api/buyer/step (ADR 0006 §3, #201)."""
from __future__ import annotations

import hmac
import logging
import os
import threading
import time
import uuid

from flask import Blueprint, jsonify, request

from multiagent.supervisor import Supervisor

from . import graph as G

bp = Blueprint("buyer", __name__)
log = logging.getLogger("buyer")
_graph = None
_sup = None
_lock = threading.Lock()


def get_graph():
    global _graph
    if _graph is None:
        with _lock:
            if _graph is None:
                from seller import market, workflow
                saver, _pool = workflow.make_checkpointer()
                kb_on = os.getenv("SELLER_MARKET_KB", "1") != "0"
                from . import tools
                from .phrasing import make_phraser
                web_on = os.getenv("BUYER_WEB_REFERENCE", "1") != "0"   # ADR 0006 §3 / #210
                phraser = make_phraser() if os.getenv("BUYER_LLM_PHRASING", "1") != "0" else None   # #211
                _graph = G.build_graph(saver, kb_fn=market.lookup if kb_on else None,
                                       web_fn=tools.web_refs if web_on else None, phraser=phraser)
    return _graph


def set_graph(graph):
    global _graph, _sup
    _graph, _sup = graph, None


def get_supervisor():
    global _sup
    if _sup is None:
        _sup = Supervisor({"buy": lambda key, ev, upd: G.run_step(get_graph(), key, ev, upd)},
                          current={"buy": lambda key: G.snapshot_response(get_graph().get_state(G.thread_config(key)))})
    return _sup


def _error(code, message, http, rid):
    return jsonify({"error": {"code": code, "message": message, "request_id": rid}}), http


@bp.route("/v2/buyer/step", methods=["POST"])
def buyer_step():
    rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex
    token = os.getenv("INTERNAL_API_TOKEN")
    if token and not hmac.compare_digest(request.headers.get("Authorization", ""), f"Bearer {token}"):
        return _error("unauthorized", "invalid internal token", 401, rid)
    body = request.get_json(silent=True) or {}
    event = body.get("event")
    if not isinstance(event, dict) or not event.get("type"):
        return _error("bad_request", "event.type is required", 400, rid)
    sid = body.get("session_id")
    if not sid:
        return _error("bad_request", "session_id is required (thread id)", 400, rid)
    event = {k: v for k, v in event.items() if k not in ("phone", "whatsapp")}
    state = body.get("state") or {}
    update = {"saved_ids": [i for i in state.get("saved_ids") or [] if isinstance(i, int)]}
    if isinstance(body.get("user_id"), int):
        update["user_id"] = body["user_id"]
    start = time.monotonic()
    try:
        out = get_supervisor().step("buy", sid, event, update)
    except Exception:
        log.exception("buyer_step failed rid=%s session=%s", rid, sid)
        return _error("buyer_unavailable", "The buying assistant is temporarily unavailable.", 503, rid)
    out["usage"]["total_ms"] = int((time.monotonic() - start) * 1000)
    out["request_id"] = rid
    log.info("buyer_step rid=%s node=%s event=%s usage=%s", rid, out["state"].get("node"), event["type"], out["usage"])
    return jsonify(out)

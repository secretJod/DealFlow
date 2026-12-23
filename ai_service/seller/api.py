"""POST /v2/seller/step: internal endpoint called by Django's /api/seller/step proxy (#107, #108)."""
import logging
import os
import time
import uuid

from flask import Blueprint, jsonify, request

from . import graph, llm

bp = Blueprint("seller", __name__)
log = logging.getLogger("seller")


def _error(code, message, http, rid):
    return jsonify({"error": {"code": code, "message": message, "request_id": rid}}), http


@bp.route("/v2/seller/step", methods=["POST"])
def seller_step():
    rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex
    token = os.getenv("INTERNAL_API_TOKEN")
    if token and request.headers.get("Authorization") != f"Bearer {token}":
        return _error("unauthorized", "invalid internal token", 401, rid)
    body = request.get_json(silent=True) or {}
    event = body.get("event")
    state = body.get("state")
    if not isinstance(event, dict) or not event.get("type"):
        return _error("bad_request", "event.type is required", 400, rid)
    if state is not None and (not isinstance(state, dict) or state.get("version") != graph.VERSION):
        return _error("bad_request", "unsupported state", 400, rid)
    for k in ("phone", "whatsapp"):  # privacy guard (ADR 0003 §6)
        if isinstance(state, dict):
            state.get("fields", {}).pop(k, None)
    start = time.monotonic()
    result = graph.step(state, event, llm=llm.groq_proposal if os.getenv("GROQ_API_KEY") else None)
    out = result.to_dict()
    out["usage"]["total_ms"] = int((time.monotonic() - start) * 1000)
    out["request_id"] = rid
    log.info("seller_step rid=%s node=%s event=%s usage=%s", rid, result.state["node"], event["type"], out["usage"])
    return jsonify(out)

import hmac
import logging
import os
import time
import uuid
from flask import Flask, request, jsonify
from dotenv import load_dotenv, find_dotenv
from router import get_intent
import rag
from agents import AINotConfigured, LLMTimeout, get_ai_response, is_configured, rewrite_query

load_dotenv(find_dotenv())
app = Flask(__name__)
# No CORS: only Django calls this service (ADR 0002).
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("ai_service")

from seller.api import bp as seller_bp  # noqa: E402  (AI Seller Assistant on LangGraph, #107)
app.register_blueprint(seller_bp)
from seller.market_ingest import bp as market_ingest_bp  # noqa: E402  ADR 0005 §3
app.register_blueprint(market_ingest_bp)
from multiagent.buyer.api import bp as buyer_bp  # noqa: E402  ADR 0006 §3
app.register_blueprint(buyer_bp)

# Check if Key is loaded on startup
print(f"--- 🔑 AI Key Check: {'Loaded' if os.getenv('GROQ_API_KEY') else 'MISSING'} ---")

from collections import OrderedDict, deque
from threading import Lock

# Per-session chat memory (issue #6). Each session keeps its last
# MAX_HISTORY_MESSAGES messages; at most MAX_SESSIONS sessions are kept (LRU).
MAX_HISTORY_MESSAGES = int(os.getenv("CHAT_MAX_HISTORY", "10"))
MAX_SESSIONS = int(os.getenv("CHAT_MAX_SESSIONS", "1000"))
# Must stay below Django's AI_CHAT_TIMEOUT_SECONDS (default 25) by ~2 s.
AI_DEADLINE_SECONDS = float(os.getenv("AI_DEADLINE_SECONDS", "22"))
RETRIEVAL_INTENTS = ("product_search", "selling_help")
chat_memory = OrderedDict()
_memory_lock = Lock()


def get_history(session_id):
    if not session_id:
        return []
    with _memory_lock:
        if session_id in chat_memory:
            chat_memory.move_to_end(session_id)
            return list(chat_memory[session_id])
    return []


def save_turn(session_id, user_msg, response):
    if not session_id:
        return
    with _memory_lock:
        history = chat_memory.get(session_id)
        if history is None:
            history = chat_memory[session_id] = deque(maxlen=MAX_HISTORY_MESSAGES)
        chat_memory.move_to_end(session_id)
        history.append({"role": "user", "content": user_msg})
        history.append({"role": "assistant", "content": response})
        while len(chat_memory) > MAX_SESSIONS:
            chat_memory.popitem(last=False)

def _internal_auth_ok():
    """ADR 0002: shared bearer token between Django and the AI service (when set)."""
    token = os.getenv("INTERNAL_API_TOKEN")
    if not token:
        return True
    return hmac.compare_digest(request.headers.get("Authorization", ""), f"Bearer {token}")


def _error(code, message, http, request_id):
    return jsonify({"error": {"code": code, "message": message, "request_id": request_id}}), http


@app.route("/v2/chat", methods=["POST"])
def chat_v2():
    """Contract v2 (ADR 0002). Body: {user_id, conversation_id, message, history?, request_id?}."""
    data = request.get_json(silent=True) or {}
    request_id = request.headers.get("X-Request-ID") or data.get("request_id") or uuid.uuid4().hex
    if not _internal_auth_ok():
        return _error("unauthorized", "invalid internal token", 401, request_id)
    if not is_configured():
        return _error("ai_unavailable", "GROQ_API_KEY is not set", 503, request_id)

    user_msg = (data.get("message") or "").strip()
    if not user_msg or len(user_msg) > 2000:
        return _error("bad_request", "message must be 1-2000 characters", 400, request_id)
    conversation_id = data.get("conversation_id")
    # Django sends history once Conversation/Message exist (#22); until then fall
    # back to the per-conversation in-process memory from #6.
    history = data.get("history")
    if not isinstance(history, list):
        history = get_history(conversation_id)
    history = history[-MAX_HISTORY_MESSAGES:]

    t0 = time.perf_counter()
    # Answer before Django's own timeout (AI_CHAT_TIMEOUT_SECONDS, default 25 s).
    deadline = time.monotonic() + AI_DEADLINE_SECONDS
    router_intent = get_intent(user_msg)
    # Bug 1: the router returns None for many real product questions ("Show me
    # iPhones under 50000"). Unknown intent is treated as product search so the
    # answer is always grounded in retrieved listings, never invented.
    intent = router_intent or "product_search"

    timings, top, stats = {}, [], None
    search_query, rewrite_method = user_msg, "none"
    if intent in RETRIEVAL_INTENTS:
        # Bug 3: follow-ups ("Any of those in Jaipur?") are rewritten into a
        # standalone query using the conversation before retrieval.
        t_rw = time.perf_counter()
        search_query, rewrite_method = rewrite_query(user_msg, history, deadline)
        timings["rewrite"] = round((time.perf_counter() - t_rw) * 1000)
        filters = {k: v for k, v in (data.get("filters") or {}).items() if v not in (None, "")}
        if intent == "product_search":
            for key, value in rag.extract_price_filters(search_query).items():
                filters.setdefault(key, value)
        try:
            top, t_ret = rag.retrieve(search_query, filters=filters or None, request_id=request_id)
            timings.update(t_ret)
        except rag.RetrievalError as exc:
            log.error("[%s] retrieval failed: %s", request_id, exc)
            return _error("retrieval_failed", "search is unavailable", 502, request_id)
        if intent == "selling_help":
            # Bug 4: appraisals are grounded in comparable DealFlow listings.
            stats = rag.price_stats(top)

    try:
        t_llm = time.perf_counter()
        reply, usage = get_ai_response(user_msg, intent, rag.format_context(top), history,
                                       deadline=deadline, stats=stats)
        timings["llm"] = round((time.perf_counter() - t_llm) * 1000)
    except LLMTimeout as exc:
        log.error("[%s] %s", request_id, exc)
        return _error("ai_timeout", "The AI took too long to respond.", 504, request_id)
    except AINotConfigured as exc:
        return _error("ai_unavailable", str(exc), 503, request_id)
    except Exception as exc:
        log.exception("[%s] LLM call failed", request_id)
        return _error("ai_unavailable", f"LLM error: {type(exc).__name__}", 503, request_id)

    shown_ids = [it["id"] for it in top]
    reply = rag.strip_invalid_citations(reply, shown_ids)
    cited = rag.extract_citations(reply, shown_ids)
    save_turn(conversation_id, user_msg, reply)
    timings["total"] = round((time.perf_counter() - t0) * 1000)
    usage["latency_ms"] = timings
    log.info("[%s] router=%s intent=%s rewrite=%s query=%r candidates=%s top=%s cited=%s usage=%s",
             request_id, router_intent, intent, rewrite_method, search_query,
             timings.get("candidates"), shown_ids, cited, usage)
    return jsonify({
        "request_id": request_id,
        "conversation_id": conversation_id,
        "intent": intent,
        "router_intent": router_intent,
        "reply": reply,
        "rewritten_query": search_query if rewrite_method != "none" else None,
        "cited_listing_ids": cited,
        "retrieved_listing_ids": shown_ids,
        "price_estimate": stats,
        "usage": usage,
    })


# Load the cross-encoder in the background at boot so the first chat doesn't
# pay the model load/download (~90 s cold). Disable with RAG_WARMUP=false.
if os.getenv("RAG_WARMUP", "true").strip().lower() in ("1", "true", "yes", "on"):
    import threading
    threading.Thread(target=rag.reranker._load, name="rerank-warmup", daemon=True).start()

from health import bp as health_bp  # noqa: E402  (issue #76)
app.register_blueprint(health_bp)

if __name__ == "__main__":
    # Using 0.0.0.0 makes it listen on all local addresses
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "5001")),
        debug=os.getenv("FLASK_DEBUG", "False").strip().lower() in ("1", "true", "yes", "on"),
    )
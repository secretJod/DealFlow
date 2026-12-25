"""GET /health (issue #76): cheap liveness/readiness for the AI service.

Never calls the LLM. Returns 200 when the service can answer chats, or 503 when
GROQ_API_KEY is missing (every chat would fail). Django's /api/health/ calls it.
Also reports the re-ranker state (#86): ready | loading | failed; it never blocks
on the model load. (release/1.0: #76 and #86 merged into one /health.)
"""
import os

from flask import Blueprint, jsonify

bp = Blueprint("health", __name__)


def _reranker_state():
    try:
        import rag  # lazy: keeps this blueprint importable on its own
    except Exception:  # pragma: no cover - rag deps missing
        return "unavailable"
    r = rag.reranker
    return "ready" if r._model is not None else ("failed" if r._failed else "loading")


@bp.get("/health")
def health():
    configured = bool(os.getenv("GROQ_API_KEY"))
    body = {
        "status": "ok" if configured else "down",
        "llm_configured": configured,
        "model": os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
        "reranker": _reranker_state(),
    }
    resp = jsonify(body)
    resp.headers["Cache-Control"] = "no-store"
    return resp, 200 if configured else 503

"""GET /health (issue #76): cheap liveness/readiness for the AI service.

Never calls the LLM. Returns 200 when the service can answer chats, or 503 when
GROQ_API_KEY is missing (every chat would fail). Django's /api/health/ calls it.
"""
import os

from flask import Blueprint, jsonify

bp = Blueprint("health", __name__)


@bp.get("/health")
def health():
    configured = bool(os.getenv("GROQ_API_KEY"))
    body = {
        "status": "ok" if configured else "down",
        "llm_configured": configured,
        "model": os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
    }
    resp = jsonify(body)
    resp.headers["Cache-Control"] = "no-store"
    return resp, 200 if configured else 503

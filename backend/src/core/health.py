"""GET /api/health/ (issue #76): readiness for load balancers and uptime checks.

Checks the database, the pgvector extension and the AI service. Returns 200
when the database and pgvector are fine. A down AI service is reported but is
"degraded", not fatal: browsing and search still work without it. Set
HEALTH_REQUIRE_AI=True to make it fatal. No secrets or error details leak out.
"""
import logging
import os
import time

import requests
from django.db import connection
from rest_framework.response import Response
from rest_framework.views import APIView

logger = logging.getLogger(__name__)


def _env_bool(name, default=False):
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def _timed(name, check):
    start = time.monotonic()
    try:
        result = check()
    except Exception as exc:  # any failure is a failed check, never a 500
        logger.warning("health check %s failed: %s", name, exc)
        result = {"ok": False}
    result["ms"] = round((time.monotonic() - start) * 1000, 1)
    return result


def check_database():
    with connection.cursor() as cur:
        cur.execute("SELECT 1")
        cur.fetchone()
    return {"ok": True}


def check_pgvector():
    with connection.cursor() as cur:
        cur.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        row = cur.fetchone()
    return {"ok": row is not None, "version": row[0] if row else None}


def ai_health_url():
    base = os.getenv("FLASK_AI_URL", "http://127.0.0.1:5001").rstrip("/")
    for suffix in ("/v2/chat", "/chat"):  # tolerate older values of FLASK_AI_URL
        if base.endswith(suffix):
            base = base[: -len(suffix)]
    return f"{base}/health"


def check_ai_service():
    timeout = float(os.getenv("HEALTH_AI_TIMEOUT_SECONDS", "2"))
    resp = requests.get(ai_health_url(), timeout=timeout)
    return {"ok": resp.status_code == 200}


class HealthView(APIView):
    authentication_classes = ()
    permission_classes = ()
    throttle_classes = ()

    def get(self, request):
        checks = {
            "database": _timed("database", lambda: check_database()),
            "pgvector": _timed("pgvector", lambda: check_pgvector()),
            "ai_service": _timed("ai_service", lambda: check_ai_service()),
        }
        required = ["database", "pgvector"] + (["ai_service"] if _env_bool("HEALTH_REQUIRE_AI") else [])
        healthy = all(checks[name]["ok"] for name in required)
        if not healthy:
            status_text = "down"
        elif all(c["ok"] for c in checks.values()):
            status_text = "ok"
        else:
            status_text = "degraded"
        resp = Response({"status": status_text, "checks": checks}, status=200 if healthy else 503)
        resp["Cache-Control"] = "no-store"
        return resp

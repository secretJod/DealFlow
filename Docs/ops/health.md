# Health checks (#76)

| Service | Endpoint | 200 | 503 |
|---|---|---|---|
| Django | `GET /api/health/` (public, no auth, `Cache-Control: no-store`) | DB + pgvector OK (`status` = `ok`, or `degraded` if the AI service is down) | DB or pgvector down (`status` = `down`) |
| AI (Flask) | `GET /health` | `GROQ_API_KEY` set | key missing: every chat would fail |

Django response:
```json
{"status": "ok", "checks": {
  "database":   {"ok": true, "ms": 1.2},
  "pgvector":   {"ok": true, "version": "0.8.0", "ms": 0.9},
  "ai_service": {"ok": true, "ms": 14.0}}}
```

- A down AI service does not fail Django's health check, because browsing and search still work. Set `HEALTH_REQUIRE_AI=True` to make it fatal.
- `HEALTH_AI_TIMEOUT_SECONDS` (default `2`). The AI URL comes from `FLASK_AI_URL`; a trailing `/chat` or `/v2/chat` is stripped.
- Error details are logged, never returned.
- Render: set the health check path to `/api/health/` (Django) and `/health` (AI).

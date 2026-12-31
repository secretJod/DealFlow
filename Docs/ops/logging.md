# Logs (#79)

- `LOG_FORMAT`: `json` in production (`DJANGO_DEBUG=False`), `text` in dev. `LOG_LEVEL` defaults to `INFO`. Logs go to stdout, which Render collects.
- `RequestIDMiddleware` keeps a safe incoming `X-Request-ID` (`[A-Za-z0-9._-]`, up to 64 characters) or makes one. It echoes the id on the response, and every log line during the request carries it.
- One access line per request:
```json
{"ts":"2026-12-15T10:00:00.123Z","level":"INFO","logger":"dealflow.access","msg":"GET /api/search 200",
 "request_id":"3f2c…","method":"GET","path":"/api/search","status":200,"duration_ms":41.7,"user_id":12}
```
- Any `extra={...}` fields on a log call become JSON keys, and exceptions appear under `exc`.
- To trace one chat turn, search the logs for its `request_id`. The AI chat proxy forwards the same id to the AI service.

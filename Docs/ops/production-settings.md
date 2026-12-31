# Production settings (#77)

These apply when `DJANGO_DEBUG=False`. `python manage.py check --deploy` is clean, and a test enforces it.

| Setting | Default | Env override |
|---|---|---|
| SSL redirect (except `/api/health/`) | on | `SECURE_SSL_REDIRECT` |
| HSTS | 1 year, subdomains | `SECURE_HSTS_SECONDS`, `SECURE_HSTS_INCLUDE_SUBDOMAINS` |
| HSTS preload | off: hard to undo, so the client opts in | `SECURE_HSTS_PRELOAD` |
| Secure, HttpOnly session cookie; secure CSRF cookie | on | — |
| `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: strict-origin-when-cross-origin` | always | — |

**Storage.** Django ≥5.1 ignores `DEFAULT_FILE_STORAGE` and `STATICFILES_STORAGE`, so uploads were going to the server's temporary disk. They now use `STORAGES`:
- Media goes to Cloudinary when `CLOUDINARY_CLOUD_NAME` is set, and to local disk otherwise (dev and tests).
- In production the app refuses to start without Cloudinary.
- Static files use WhiteNoise's compressed manifest storage. The Docker image runs `collectstatic` at build time.

**gunicorn** (`backend/gunicorn.conf.py`). The Dockerfile now runs `gunicorn -c gunicorn.conf.py src.core.wsgi:application`.

| | Default | Env |
|---|---|---|
| bind | `0.0.0.0:$PORT` (8000) | `PORT` |
| workers | min(2×CPU+1, 4) | `WEB_CONCURRENCY` |
| threads (gthread) | 4 | `GUNICORN_THREADS` |
| timeout | 40 s; must stay above `AI_CHAT_TIMEOUT_SECONDS` (25) | `GUNICORN_TIMEOUT` |
| max requests (+jitter) | 1000 (+100) | `GUNICORN_MAX_REQUESTS` |

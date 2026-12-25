# Environment variables

Secure by default: with no env vars set, the apps run in **production mode** (debug off).

## backend (Django) — `backend/.env.example`

| Variable | Prod | Dev | Notes |
|---|---|---|---|
| `DJANGO_DEBUG` | unset / `False` | `True` | Accepts `1/true/yes/on`. Default **False**. |
| `DJANGO_SECRET_KEY` | **required** | optional | With debug off and no key, startup fails with `ImproperlyConfigured`. Generate: `python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"` |
| `DJANGO_ALLOWED_HOSTS` | e.g. `dealflow-api.onrender.com` | — | Comma-separated. `localhost,127.0.0.1` auto-added in debug. |
| `CORS_ALLOWED_ORIGINS` | e.g. `https://dealflow.onrender.com` | — | Comma-separated origins. `http://localhost:5173,http://127.0.0.1:5173` auto-added in debug. Also used as `CSRF_TRUSTED_ORIGINS`. |
| `DATABASE_URL` | Neon URL | local Postgres | |
| `AI_CHAT_TIMEOUT_SECONDS` | `25` | `25` | How long Django waits for the AI service's `/v2/chat` (#74). On timeout, `/api/ai/chat/` returns 504 with a friendly `reply`. Invalid or ≤0 values fall back to 25. **Keep it above the AI service's `AI_DEADLINE_SECONDS` (default 22) plus ~2 s**, so the AI's own deadline error arrives before Django gives up. |
| `CLOUDINARY_CLOUD_NAME` / `_API_KEY` / `_API_SECRET` | required | optional | |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | same | Listing embeddings (#17). Must output 384-d vectors; changing it marks every embedding stale, so run `manage.py embed_listings`. |
| `EMBEDDINGS_ON_SAVE` | `True` | `True` | Embed a listing after create/update (only when its text changed). |
| `EMBEDDINGS_ASYNC` | `True` | `True` | Run the embedding on a background thread so requests aren't slowed down. Tests set it to `False`. |

When debug is off, secure cookies and `SECURE_PROXY_SSL_HEADER` (Render terminates TLS) are enabled.

## ai_service (Flask) — `ai_service/.env.example`

| Variable | Default | Notes |
|---|---|---|
| `GROQ_API_KEY` | — | required |
| `FLASK_DEBUG` | `False` | Werkzeug debugger allows remote code execution — never enable in prod. |
| `PORT` | `5001` | |

## Local dev quick start
```bash
cp backend/.env.example backend/.env      # DJANGO_DEBUG=True already set
# Django does not auto-load .env — export it in your shell first:
(cd backend && set -a && source .env && set +a && python manage.py runserver)
cp ai_service/.env.example ai_service/.env
```

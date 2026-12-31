# DealFlow: production readiness (go/no-go)

**Target go-live:** 2026-12-15 · **Audited:** `origin/main` @ `26cf1ae`, 2026-12-14 · **Auditor:** Architect

Legend: ✅ ready (merged to main) · 🟡 fix in an open PR (needs QA + client merge) · ❌ not started · ⚠️ accepted risk (client must sign off).
**Rule:** we go live only when every 🔴 blocker is ✅. DevOps deploys only after the client says "go".

> **Headline:** `main` is **NO-GO** today. Most fixes already exist in open PRs (#51, #62, #65, #75 …) and only
> need QA plus client merge. The new items below (🔴 B1–B6) need small PRs tonight.

## 0. Merge train (owner: client; QA verifies each)
`#51 → #70 → #91 → #93 → #94 → #95 → #90 → #96 → #64 → #65 → #61 → #62 (+#75) → #72 → #68 → #69 → #54 → #58 → #67 → #48 → #55 → #63`
None of Phase 1 is on `main` yet: `main` still sends the whole inventory to the LLM and uses the old `/chat`.

## 1. Security
| # | Item | Status | Evidence / fix | Owner |
|---|---|---|---|---|
| 🔴 B1 | **Listing edit/delete is limited to the owner** | 🟡 PR #91 (#82, dup #87) | `ListingDetailAPIView` allows `PUT/PATCH/DELETE` for **any** authenticated user, so a user can delete other people's listings. Add an `IsOwnerOrReadOnly` permission + tests | Backend-Dev |
| 🔴 B2 | Secrets not in git | ✅ | `.env` is gitignored, no `gsk_` keys in history, no `.env` files tracked. `backend/full_backup.json` has no `auth.user` rows. Recommend deleting it from the repo anyway (it holds data, not code) | DevOps |
| 🔴 B3 | `DEBUG` off by default; `SECRET_KEY` required in prod | ✅ | `settings.py` raises `ImproperlyConfigured` without a key | — |
| | `ALLOWED_HOSTS` / `CORS_ALLOWED_ORIGINS` from env, no wildcards | ✅ code / ❌ env | Code is correct. DevOps must set the Render values for the real domains | DevOps |
| 🔴 B4 | Flask CORS | ❌ on main | `CORS(app)` allows every origin on `main`. Removed in #62 (the browser never calls Flask directly) | Architect (#62 merge) |
| | Flask ↔ Django internal auth | ❌ env | `INTERNAL_API_TOKEN` must be set on both services (#62) | DevOps |
| | JWT lifetimes | ⚠️ | Access 60 min, refresh 1 day, no rotation or blacklist. Recommend access 15 min with `ROTATE_REFRESH_TOKENS` + `BLACKLIST_AFTER_ROTATION` (needs a frontend refresh flow). Accept 60/1d for launch? | Backend-Dev / client |
| | Rate limits | 🟡 PR #94 + #62 | AI chat throttle 20/min is in #62. `/api/token/` and `/api/register/` have **no** throttle, so brute force is possible. Add `AnonRateThrottle` (e.g. `5/min` on token, `10/h` on register) | Backend-Dev |
| | Password policy | 🟡 PR #94 | `RegisterView` calls `create_user` without `validate_password`, so `"a"` is accepted. Add `AUTH_PASSWORD_VALIDATORS` + validation | Backend-Dev |
| 🔴 B5 | HTTPS headers | 🟡 PR #93 | Only secure cookies + proxy header are set. Add when `not DEBUG`: `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS=31536000` (+`INCLUDE_SUBDOMAINS`), `SECURE_CONTENT_TYPE_NOSNIFF`, `SECURE_REFERRER_POLICY="same-origin"`, `X_FRAME_OPTIONS="DENY"`. Check with `manage.py check --deploy` = 0 warnings | Backend-Dev |
| | Flask debug off | ✅ | `FLASK_DEBUG` defaults to False | — |
| | Dependency CVEs | 🟡 PR #70 | semantic-router / litellm CVE-2026-42208: fix in #70 | Backend-Dev (#70) |
| | Admin exposure | ⚠️ | `/admin/` public on the default path. Use a strong superuser password; optionally move it to `ADMIN_URL` from env | DevOps |

## 2. Data
| # | Item | Status | Evidence / fix | Owner |
|---|---|---|---|---|
| | Migrations apply cleanly on an empty DB | ✅ | 0001–0003 (0003 = `VectorExtension` + HNSW). More arrive with #64/#68: re-check after the merge train | QA |
| | Migrations run on deploy | ❌ | No release step. Render `preDeployCommand: python manage.py migrate --noinput` (+ `collectstatic`) | DevOps |
| | pgvector on Neon | ❌ verify | `CREATE EXTENSION vector` is in migration 0003; confirm on the prod branch: `SELECT extversion FROM pg_extension WHERE extname='vector'` | DevOps |
| | Embeddings backfilled | ❌ | After #64: `python manage.py embed_listings` on prod, or search/RAG returns nothing | DevOps |
| | Seed data | ✅ decided | Client 2026-12-27: no dummy data. Seed command and fixtures removed; real prices go to `market_price` (Docs/features/market-knowledge-base.md) | Backend |
| | Backups / PITR | ❌ verify | Neon PITR window (free = 24 h; Launch = 7 d). Take a named branch snapshot `pre-launch-2026-12-15` before the first migrate. Restore drill: create a branch from the timestamp and run a smoke test | DevOps |
| 🔴 B6 | Media storage | 🟡 PR #93 | **Django 6.0 removed `DEFAULT_FILE_STORAGE`/`STATICFILES_STORAGE`**, so both settings are silently ignored. Uploads go to local disk (wiped on every Render deploy) and WhiteNoise doesn't compress or hash files. Replace them with the `STORAGES = {"default": cloudinary…, "staticfiles": whitenoise…}` dict | Backend-Dev |
| | DB connections | ✅ | `conn_max_age=600`, `conn_health_checks=True`. Use the Neon **pooled** URL (`-pooler`) | DevOps |

## 3. Reliability
| # | Item | Status | Evidence / fix | Owner |
|---|---|---|---|---|
| 🔴 | Production web servers | ❌ #85 | `backend/Dockerfile` runs `manage.py runserver`; Flask runs `app.run()`. gunicorn is already in both lockfiles. Use `gunicorn src.core.wsgi -w 2 -b 0.0.0.0:$PORT --timeout 30` and `gunicorn app:app -w 1 --threads 4 -b 0.0.0.0:$PORT --timeout 30` | DevOps |
| | Health checks | 🟡 PR #90 (Django + Flask) | No endpoints. Add `GET /api/health/` (Django: DB `SELECT 1`) and `GET /health` (Flask: returns `reranker: ready|loading`), and point Render `healthCheckPath` at them | Backend-Dev (Django), Architect (Flask) |
| | Timeouts chain | ✅ in #62/#75 | Groq 10 s/attempt × 2 → AI deadline 22 s < Django 25 s < gunicorn 30 s. On `main` today: Django 10 s, Groq 60 s + 2 hidden retries (the 504s seen in the bot test) | Architect |
| | Model warm-up | ✅ in #62 | Re-ranker loads in a background thread at boot and requests never wait for it (search order meanwhile). Router + bge embedder load at import | Architect |
| | Cold starts / memory on Render | ❌ | torch + cross-encoder + semantic-router need **~1–1.5 GB RAM**: the free/Starter 512 MB tier will OOM. Use Standard (2 GB) for `ai_service`, or set `RAG_RERANK=off` on a small plan. Free plan sleeps after 15 min (30–60 s cold start): use a paid plan or an uptime ping on `/health`. Bake the HF models into the Docker image (`HF_HOME`, download at build) | DevOps |
| | Error format + request IDs | ✅ in #62 | `{error:{code,message,request_id}}`, `X-Request-ID` | — |
| | Logging / alerting | 🟡 PR #95 (alerting: DevOps) | `print()` in views, no `LOGGING`. Minimum: JSON logs to stdout + a Render alert on 5xx; Sentry optional | Backend-Dev / DevOps |
| | Pagination | ❌ | `GET /api/listings/` returns all rows. Set `DEFAULT_PAGINATION_CLASS` (needs a frontend change) or cap with `?limit` | Backend-Dev + Frontend-Dev |
| | CI green on main | ❌ | CI runs 0 Django tests until #51 | Backend-Dev (#51) |
| | Smoke test after deploy | ❌ | QA script: register → login → create listing → search → chat (product/sell/policy) → delete own listing → delete someone else's (expect **403**) | QA |
| | Rollback plan | ❌ | Render "rollback to previous deploy" + Neon branch restore; DevOps writes it in the runbook | DevOps |

## 4. Cost
| Item | Status | Notes | Owner |
|---|---|---|---|
| Groq | ⚠️ | ~2 LLM calls per chat (rewrite + answer), ≤700 output tokens, `reasoning_effort=low`. 20/min/user throttle caps abuse. Set a spending limit in the Groq console | Client / DevOps |
| Render | ❌ decide | Backend Starter + AI Standard + static frontend (free). Client to approve the monthly plan | Client |
| Neon | ✅ | Free/Launch is enough for current data; autosuspend OK (Django health checks reconnect) | DevOps |
| Cloudinary | ✅ | Free tier (25 credits) | — |

## Sign-off
| Area | Owner | Status |
|---|---|---|
| Security blockers B1, B4, B5 + throttles + password | Backend-Dev / Architect | ❌ |
| Data B6 + migrate step + pgvector + backup snapshot | Backend-Dev / DevOps | ❌ |
| Reliability: gunicorn, health, Render plan | DevOps / Architect | ❌ |
| QA smoke on staging | QA | ❌ |
| **GO** | Client | ⏳ |

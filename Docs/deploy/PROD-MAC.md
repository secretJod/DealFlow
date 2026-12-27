# DealFlow on prod-mac: slot 3, https://dealflow.karanupadhyay1220.workers.dev (#137)

This doc follows `Docs/deploy/AQSPACE-PROD-MAC-GUIDE.md` and the scripts installed on prod-mac (`/Users/deploy/prod/bin/deploy-app.sh`, `prodctl`, `compose-policy.py`, `tunnel-run.sh`, all read-only).

**Serving:** `https://dealflow.karanupadhyay1220.workers.dev` → Cloudflare Worker → cloudflared quick tunnel (`com.prod.tunnel.dealflow`) → `127.0.0.1:8300` → nginx gateway.
zrok is not live. The `dealflow` zrok name is reserved, and `dealflow.shares.zrok.io` is already accepted as a second allowed host, for later.

## Stack and measured memory (production builds only)

| service | image (unpacked / compressed) | mem_limit | **measured idle** | notes |
|---|---|---|---|---|
| gateway: nginx:alpine + built React | 76 MB / 22 MB | 64m | **8 MiB** | no Node at runtime; the only published port is 127.0.0.1:8300 |
| backend: Django, gunicorn 1×8 gthread | 318 MB / 64 MB | 384m | **120 MiB** | multi-stage; static files collected at build |
| ai_service: Flask, gunicorn 1×8, **ONNX/fastembed, no torch** | ≈630 MB / 354 MB | 768m | **293 MiB** (peak with all 3 models loaded: **617 MiB**) | models baked in at build: MiniLM router, bge-small, ms-marco reranker |
| db: pgvector/pgvector:pg16 | 160 MB compressed | 384m | **28 MiB** | shared_buffers 64MB, max_connections 30 |
| scheduler (weekly `ingest_market_prices --refresh --max-credits 300`, ADR 0005) | same image as backend | 384m | **≈1 MiB** (sleeping shell; a run is Django + bge) | stamp in `data/dealflow/scheduler`, so redeploys never re-run it |
| migrate (one-off) | same image as backend | 384m | 0 after it exits | `migrate` + `embed_listings`, then exits |
| **total** | ≈1.2 GB on disk per release | **1.94 GiB ceiling** (1.56 without the scheduler) | **≈450 MiB idle** | about 4.4 GiB is free in the VM, so no Colima change is needed |

The figures above were measured on 2026-12-24 with `docker stats` on the full production stack built locally (arm64), after health turned green and a few chat calls.
The switch from torch to ONNX comes from the Architect (#141/#142/#144). Parity was checked: identical router intents on 8/8 test queries, and bge/reranker cosine 1.0.

**Health chain:** db healthy → migrate exits 0 → ai_service `/health` → backend `/api/health/` (database + pgvector + AI, `HEALTH_REQUIRE_AI=True`) → gateway.
A cold start takes about 40 s. `wait_healthy 300` in deploy-app.sh has plenty of margin.
The real `compose-policy.py` passes (exit 0) on this overlay: one port, 8300; binds only `deploy/nginx.conf:ro` and `data/dealflow/media`.

## Client steps on prod-mac (as `secret`, sudo), in order

### 1. `~/prod/config/prod.env`: add

```
APP_DEALFLOW_SLOT=3
APP_DEALFLOW_REPO=DealFlow
APP_DEALFLOW_PORT=8300
APP_DEALFLOW_ADMIN_PORTS=""
APP_DEALFLOW_METRICS=20243
APP_DEALFLOW_HEALTH=/api/health/
APP_DEALFLOW_SQLITE=
APP_DEALFLOW_HOST_HEADER=dealflow.karanupadhyay1220.workers.dev
CF_WORKER_DEALFLOW=dealflow
```

`HOST_HEADER` is **required**. Without it the quick tunnel forwards a random `*.trycloudflare.com` Host, and Django rejects it with 400.

### 2. `runtime/deploy-app.sh`: paste these changes (diff against the installed copy)

```diff
-case "$APP" in links|aqspace) ;; *) die "app '$APP' is not in the confirmed list (links, aqspace)" ;; esac
+case "$APP" in links|aqspace|dealflow) ;; *) die "app '$APP' is not in the confirmed list (links, aqspace, dealflow)" ;; esac
```

In `compose()`:

```diff
     aqspace) ( cd "$dir" && GIT_SHA="$sha" AQ_DATA_DIR="$PROD_ROOT/data/aqspace" \
                COMPOSE_FILE="docker-compose.yml:deploy/docker-compose.prod.yml" \
                docker compose -p aqspace "$@" ) ;;
+    dealflow) ( cd "$dir" && GIT_SHA="$sha" DF_DATA_DIR="$PROD_ROOT/data/dealflow" \
+               COMPOSE_FILE="docker-compose.yml:deploy/docker-compose.prod.yml" \
+               docker compose -p dealflow "$@" ) ;;
   esac
```

In `inject_env()`:

```diff
              mkdir -p "$PROD_ROOT/data/aqspace"/{api,output,tmp,whisper-models} ;;
+    dealflow) install -m 600 "$BASE/shared/root.env"    "$dir/.env"
+              install -m 600 "$BASE/shared/backend.env" "$dir/deploy/backend.env"
+              install -m 600 "$BASE/shared/ai.env"      "$dir/deploy/ai.env"
+              mkdir -p "$PROD_ROOT/data/dealflow"/{media,scheduler} ;;
   esac
```

In `activate()`:

```diff
              compose "$dir" "$sha" up -d --remove-orphans --no-build ;;
+    dealflow) if ! docker image inspect "dealflow-ai:$sha" >/dev/null 2>&1 || \
+                 ! docker image inspect "dealflow-backend:$sha" >/dev/null 2>&1 || \
+                 ! docker image inspect "dealflow-gateway:$sha" >/dev/null 2>&1; then
+               log "dealflow: building images for $sha (native arm64, cached layers)"
+               compose "$dir" "$sha" build
+             fi
+             compose "$dir" "$sha" up -d --remove-orphans --no-build ;;   # migrate runs inside up
   esac
```

In `prune()`:

```diff
-  case "$APP" in aqspace) repos="aqspace-notes-ai aqspace-api" ;; links) repos="ghcr.io/secretjod/url-shortner" ;; esac
+  case "$APP" in aqspace) repos="aqspace-notes-ai aqspace-api" ;; links) repos="ghcr.io/secretjod/url-shortner" ;;
+                 dealflow) repos="dealflow-ai dealflow-backend dealflow-gateway" ;; esac
```

The header comment can also say: "dealflow uses $PROD_ROOT/data/dealflow (media) + volume dealflow_pgdata".

### 3. `runtime/prodctl`: paste

```diff
     aqspace) ( cd "$dir" && GIT_SHA="$sha" AQ_DATA_DIR="$PROD_ROOT/data/aqspace" COMPOSE_FILE="docker-compose.yml:deploy/docker-compose.prod.yml" docker compose -p aqspace "$@" ) ;;
-    *) echo "app must be links or aqspace"; exit 2 ;;
+    dealflow) ( cd "$dir" && GIT_SHA="$sha" DF_DATA_DIR="$PROD_ROOT/data/dealflow" COMPOSE_FILE="docker-compose.yml:deploy/docker-compose.prod.yml" docker compose -p dealflow "$@" ) ;;
+    *) echo "app must be links, aqspace or dealflow"; exit 2 ;;
```

Then replace `links aqspace` with `links aqspace dealflow` in these lists: `status`, `urls`, `edge` → `apps_list`, and `prune`.

```diff
-  services) for j in colima runner.links runner.aqspace tunnel.links tunnel.aqspace monitor backup; do
+  services) for j in colima runner.links runner.aqspace runner.dealflow tunnel.links tunnel.aqspace tunnel.dealflow monitor backup; do
```

Usage text: `prodctl logs <app> [service]   follow container logs (links | aqspace | dealflow)`.

### 4. `bin/setup.sh`: add `dealflow` next to `aqspace` in each loop

I can't read setup.sh: it is in your account, not deploy's. The pattern is the same as aqspace:

| phase | add |
|---|---|
| `phase_github` | repo `secretJod/DealFlow`: `production` environment, runner registration |
| `phase_cloudflare` | Worker `dealflow` (`CF_WORKER_DEALFLOW`) → `dealflow.karanupadhyay1220.workers.dev` |
| `phase_runners` | runner name `prod-mac-dealflow`, label **`prod-dealflow`**, dir `/Users/deploy/prod/runners/dealflow` |
| `phase_services` | LaunchDaemons `com.prod.runner.dealflow` and `com.prod.tunnel.dealflow` (`tunnel-run.sh dealflow`, metrics `127.0.0.1:20243`) |

In practice, in every `for app in links aqspace` loop (or `case` list) in setup.sh, add `dealflow`.

### 5. Install

```
sudo ~/prod/bin/setup.sh files
```

### 6. Secrets: run on the dev Mac, in the DealFlow repo

```
cp deploy/env.production.example deploy/.env.production    # git-ignored
# fill in DJANGO_SECRET_KEY, POSTGRES_PASSWORD, GROQ_API_KEY, TAVILY_API_KEY,
# INTERNAL_API_TOKEN, CLOUDINARY_* (optional); variables: GOOGLE_CLIENT_ID = VITE_GOOGLE_CLIENT_ID
scripts/push-prod-env.sh
```

### 7. Runner, tunnel and edge

```
sudo ~/prod/bin/setup.sh github runners services     # gh browser login
# then, as deploy:
prodctl edge create dealflow
prodctl status                                       # [dealflow] runner online, tunnel URL
```

### 8. Merge PR #139

Merge only after the runner exists. CI runs on `main`, then Deploy: guard → policy → build → health → live (or rollback).

Check: `curl https://dealflow.karanupadhyay1220.workers.dev/api/health/` returns `{"status":"ok",...}`.

## Google Sign-In in production (#150, ADR 0004)

- **Settings:** `GOOGLE_CLIENT_ID` goes to Django (`backend.env`, used for the `aud` check). `VITE_GOOGLE_CLIENT_ID` is a build arg of the gateway image, baked into the React bundle. Both are `[variables]` in `deploy/.env.production` with the **same value**; deploy.yml warns if they differ or are empty. The client id is public; it is not a secret.
- **Changing the client id** needs a new gateway image. Deploys skip the build when `dealflow-gateway:<sha>` already exists, so push a commit, or delete that image on prod-mac and redeploy.
- **Google Cloud console** (OAuth client, type "Web application"): Authorized JavaScript origins = `https://dealflow.karanupadhyay1220.workers.dev` and `http://localhost:5173` (dev). No redirect URI is needed for the GIS button flow.
- **Refresh cookie behind the tunnel:**
  - The browser only ever talks to the workers.dev origin, so the cookie is first-party (`SameSite=Lax`, `Path=/api/auth/`, `HttpOnly`, `Secure`).
  - `APP_DEALFLOW_HOST_HEADER` makes Django see Host = the workers.dev host, which is in ALLOWED_HOSTS.
  - nginx always sends `X-Forwarded-Proto: https` (prod Django trusts it through `SECURE_PROXY_SSL_HEADER`), so `request.is_secure()` is true and Secure cookies are set. Verified through the gateway: the `csrftoken` cookie came back `Secure`.
  - nginx passes `Set-Cookie` through unchanged.
  - The SPA document is served with `Cross-Origin-Opener-Policy: same-origin-allow-popups` so the Google popup can return the credential.
  - The frontend calls `/api/...` on the same origin, so no CORS preflight or credentials setup is needed in production.

## PORTS.md: slot 3 row to paste

```
| 3 | dealflow (DealFlow) | **8300** | gateway (nginx) : 8080 | web entry + API | yes, via dealflow.karanupadhyay1220.workers.dev (metrics 20243) |
```

Internal-only table rows:

```
| dealflow | backend : 8000 (Django/gunicorn) |
| dealflow | ai_service : 5001 (Flask/gunicorn, ONNX) |
| dealflow | db : 5432 (Postgres + pgvector) |
```

## Operations

- **Internal endpoints:** the gateway returns 404 for `/api/internal/*` (search-usage, market-prices). ai_service reaches Django directly at `backend:8000`. Check: `scripts/ci/gateway_check.sh`.
- **No seed data:** nothing in compose, the images or deploy loads fixtures or seeds (ADR 0005). Prod starts with zero listings. A DB that was ever seeded (dev/staging only) is cleaned with `manage.py purge_seed_data` (dry run) and then `--yes` (#187). Prod is never seeded, so it doesn't need this.
- **Market refresh:** `prodctl logs dealflow scheduler`. To force a run, delete `data/dealflow/scheduler/market_refresh.last`; it runs within the hour.

- **Rollback:** automatic when health fails. By hand: `deploy-app.sh rollback dealflow`. Images tagged `:<sha>` are kept for the current and previous releases.
- **Logs:** `prodctl logs dealflow backend` (or `ai_service`, `db`, `gateway`).
- **Backup:** `prodctl ps dealflow`, then `docker exec dealflow-db-1 pg_dump -U dealflow dealflow_db > dealflow.sql`.
- **POSTGRES_PASSWORD:** don't change it after the first deploy. It is stored in the `dealflow_pgdata` volume.
- **Backend workers: decided 2026-12-24, 1 worker / 384 MB.** gunicorn runs 1 gthread worker × 8 threads (`WEB_CONCURRENCY=1`, `GUNICORN_THREADS=8`, timeout 40 s). Django is I/O-bound, and a single worker holds only one bge copy (~130 MB) once /api/search embeds queries (#65): about 60 + 130 MiB plus headroom fits in 384m.
- **Known gap:** Django admin CSS stays unstyled until #93 (STORAGES + app order) is merged. The app itself is not affected.

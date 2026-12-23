# DealFlow on prod-mac: slot 3, https://dealflow.shares.zrok.io (#137)

This replaces the Render/Neon plan (#85 / PR #134). It follows the platform docs in `~/prod`
(ADDING-AN-APP.md, PORTS.md, PROD-SETTINGS.md, docs/07-strict-pipeline.md), with aqspace as the model:
images are built on the Mac and released by `deploy-app.sh`.

## What the repo provides

| file | purpose |
|---|---|
| `docker-compose.yml` | base stack (dev); the overlay changes it for production |
| `deploy/docker-compose.prod.yml` | production overlay: gateway on **127.0.0.1:8300 only**, other services internal, limits, logs |
| `deploy/gateway.Dockerfile`, `deploy/nginx.conf` | nginx serves the built React app (`VITE_API_URL=""`) and proxies `/api`, `/admin`, `/static` to Django |
| `ai_service/Dockerfile`, `ai_service/gunicorn.conf.py` | AI service: CPU-only torch, gunicorn |
| `.github/workflows/deploy.yml` | runs on the `prod-dealflow` runner after CI is green on `main` |
| `deploy/env.production.example`, `scripts/push-prod-env.sh` | the settings template and the uploader to the GitHub `production` environment |

**Services.** All have `restart: unless-stopped`, json-file logs of 10m × 3, no privileged mode, no host network and no docker socket. The startup order is enforced with `depends_on` conditions.

| service | mem_limit | published | state |
|---|---|---|---|
| db (pgvector/pgvector:pg16) | 320m | no (internal network) | volume `dealflow_pgdata` |
| migrate (one-off) | 768m | no | runs `migrate`, then `embed_listings` (skipped until #64 is merged), then exits |
| ai_service (gunicorn 1 worker × 8 threads) | 1280m | no | volume `dealflow_hf_cache` (models download on first boot) |
| backend (gunicorn 2 workers) | 512m | no | `${DF_DATA_DIR}/media` |
| gateway (nginx) | 64m | **127.0.0.1:8300** | none (`nginx.conf` mounted `:ro`, media `:ro`) |

The long-running services total **2.12 GiB**. The migrate container exits before the backend starts. This stays under the 2.5 GiB budget in the 5 GiB Colima VM that DealFlow shares with aqspace.

**Health.** The ai_service turns healthy only after its models are loaded. The backend's `/api/health/` returns 200 only when the database, pgvector and the AI service are all OK (`HEALTH_REQUIRE_AI=True`). The gateway starts only after the backend is healthy. So `127.0.0.1:8300/api/health/` turns green only when the whole stack is warm, and deploy-app.sh rolls back if it doesn't.

## Steps for the client on prod-mac (in order)

### 1. `~/prod/config/prod.env`: add these lines

```
APP_DEALFLOW_SLOT=3
APP_DEALFLOW_REPO=DealFlow
APP_DEALFLOW_PORT=8300
APP_DEALFLOW_ADMIN_PORTS=""
APP_DEALFLOW_HEALTH=/api/health/
APP_DEALFLOW_ZROK_NAME=dealflow
APP_DEALFLOW_SQLITE=
```

There is no `CF_WORKER_DEALFLOW` line: DealFlow is served by zrok only.

### 2. `~/prod/runtime/deploy-app.sh`: add a dealflow block next to aqspace's

- **case list:** `links|aqspace|dealflow)`
- **`compose()`:**
  `docker compose -p dealflow -f docker-compose.yml -f deploy/docker-compose.prod.yml "$@"`
  The environment must include `GIT_SHA=<sha>` and `DF_DATA_DIR=/Users/deploy/prod/data/dealflow`.
- **`inject_env()`:** copy the files written by deploy.yml into the release, all with mode 600:
  ```
  shared/root.env    -> <release>/.env
  shared/backend.env -> <release>/deploy/backend.env
  shared/ai.env      -> <release>/deploy/ai.env
  ```
  Also run `mkdir -p /Users/deploy/prod/data/dealflow/media`.
- **`activate()`:** `compose build` (native arm64), then `compose up -d --remove-orphans`.
  The one-off `migrate` service runs as part of `up`, so no separate first-boot step is needed.
  **Health:** `http://127.0.0.1:8300/api/health/`. Allow about 10 minutes on the very first deploy, because the HF models download then. Later deploys take about 1 minute.
- **compose-policy:** the only port is the registered `127.0.0.1:8300`. The bind mounts are `deploy/nginx.conf` (read-only, inside the release) and `data/dealflow/media`. No service writes to its own code, so `RW_CODE_OK` is not needed.

### 3. `prodctl` and `bin/setup.sh`

- `prodctl compose_in`: add `dealflow)` with the same compose line as in step 2.
- `bin/setup.sh`: add `dealflow` to the loops in `phase_github` (repo `secretJod/DealFlow`), `phase_runners` (runner `prod-mac-dealflow`, label `prod-dealflow`, dir `/Users/deploy/prod/runners/dealflow`) and `phase_services` (the zrok share for `dealflow` → `http://127.0.0.1:8300`). Skip `phase_cloudflare`.

### 4. Run on prod-mac

```
zrok create name dealflow                # already done (reserved)
~/prod/bin/setup.sh files
~/prod/bin/setup.sh github runners services
~/prod/bin/prodctl status                # dealflow runner online, zrok share up
```

### 5. Secrets: run on your dev machine, in the DealFlow repo

```
cp deploy/env.production.example deploy/.env.production   # git-ignored
# fill in the values (see the comments in the file)
scripts/push-prod-env.sh
```

### 6. First deploy

Merge the PR. CI runs on `main`, then **Deploy** runs on prod-mac. To redeploy by hand, use
`scripts/gh.sh workflow run Deploy --ref main`.

Check that https://dealflow.shares.zrok.io/api/health/ returns `{"status":"ok",...}`.

## PORTS.md: slot 3 row to paste

```
| 3 | dealflow (DealFlow) | **8300** | gateway (nginx) : 8080 | web entry + API | yes, via dealflow.shares.zrok.io |
```

Internal-only table rows:

```
| dealflow | backend : 8000 (Django/gunicorn) |
| dealflow | ai_service : 5001 (Flask/gunicorn) |
| dealflow | db : 5432 (Postgres + pgvector) |
```

## Rollback and operations

- **Rollback:** deploy-app.sh rolls back automatically when health fails. To roll back by hand, use `deploy-app.sh rollback dealflow`. The previous images are kept, tagged `:<sha>`.
- **Logs:** `docker compose -p dealflow logs -f backend ai_service`.
- **Backup:** `docker compose -p dealflow exec db pg_dump -U dealflow dealflow_db > dealflow.sql`.
- **POSTGRES_PASSWORD:** don't change it after the first deploy. It is stored in the database volume.

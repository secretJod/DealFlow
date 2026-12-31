# Run DealFlow locally (one command)

> Client request 2026-12-28. The setup is DevOps's PR #221 (`Makefile` + `docker-compose.yml`). Docs issue #219.

## 1. Start
```bash
git clone https://github.com/secretJod/DealFlow.git && cd DealFlow
make up        # = docker compose up --build -d --wait  (needs Docker Compose v2.24+)
```
| Open | URL |
|---|---|
| App (frontend, Vite) | http://localhost:5173 |
| API (Django) | http://localhost:8000 (health: `/api/health/`) |
| AI service (Flask) | http://localhost:5001 (health: `/health`) |
| Postgres + pgvector | `localhost:5432` (set `DB_PORT=5433` if 5432 is taken) |

**How long:** about **30 s** with a warm Docker cache, measured by DevOps on a clean copy. The **first** build takes longer because the AI image downloads and bakes its embedding models (fastembed/ONNX, no torch). `--wait` returns only when every service is healthy.

**Start order** (healthchecks + `depends_on`): db → ai (`/health`) → backend (runs `migrate --noinput`, then `/api/health/`) → frontend.

## 2. Keys (all optional)
Each service reads **its own** `.env` file if it exists. Copy the matching `.env.example` first. Shell `export`s are **not** read.

| File | Variables | Without them |
|---|---|---|
| `ai_service/.env` | `GROQ_API_KEY`, `TAVILY_API_KEY`, `SEARCH_PROVIDER=tavily` | The AI replies that it's unavailable; there's no web research |
| `backend/.env` | `GOOGLE_CLIENT_ID`, `CLOUDINARY_*` | No Google sign-in; no Cloudinary image uploads |
| `frontend/.env` | `VITE_GOOGLE_CLIENT_ID` (the **same** ID as the backend) | The Google button is hidden or fails |

Compose sets `DATABASE_URL`, the service URLs and `INTERNAL_API_TOKEN` (default `local-dev-internal-token`, the same for backend and AI) itself. To override the token, set `INTERNAL_API_TOKEN` in a root `.env`; don't put it in the service `.env` files. After changing a `.env`, run `make up` again. Google Cloud setup: [auth/google-sign-in.md §3](auth/google-sign-in.md#3-client-setup-google-cloud-one-time-about-10-minutes).

## 3. Everyday commands
| Command | Does |
|---|---|
| `make up` | Build (cached) and start everything, waiting until healthy |
| `make logs` | Follow the logs of all services |
| `make ps` | Status and health of each service |
| `make down` | Stop (**keeps** the DB data) |
| `make build` | Rebuild the images only |
| `make createsuperuser` | Create a Django admin user (`/admin/` keeps its password login; the app uses Google only) |
| `make shell` | Django shell in the backend container |
| `make clean` | Stop **and delete** the DB and node_modules volumes: a fresh start, and **all local data is lost** |

**Hot reload (expected; QA hasn't verified it yet):** the code is bind-mounted, so Vite HMR (polling), Django runserver and the Flask debug server should reload on save. `npm ci` reruns only when `package-lock.json` changes.

**Data:** the database starts **empty**. There's no dummy data (client decision 2026-12-27). Real market prices come from `ingest_market_prices` (see [features/market-knowledge-base.md](features/market-knowledge-base.md)), which uses Tavily credits.

## 4. Troubleshooting
| Problem | Fix |
|---|---|
| `make up` fails with "port is already allocated" | Something else is using 5173, 8000, 5001 or 5432. Stop it, or use `DB_PORT=5433 make up` for the DB. |
| A service is unhealthy | `make ps`, then `make logs`. For the backend it's usually a failed migration. For the AI service it's usually still inside its start period (20 s + up to 30 retries). The healthcheck only checks liveness, so a missing `GROQ_API_KEY` doesn't block startup; `/health` then returns **503**, which is expected. Models are downloaded during `docker compose build`, not at runtime. |
| Google button: `origin_mismatch` | Add `http://localhost:5173` under Authorized JavaScript origins |
| Signed out after every reload | `GOOGLE_CLIENT_ID` (backend) ≠ `VITE_GOOGLE_CLIENT_ID` (frontend), or one of them is missing |
| Build hangs on PyPI or npm | Docker's network/DNS. See the README troubleshooting section (Docker Desktop proxy/DNS) |
| Start completely fresh | `make clean && make up` (**deletes the local DB**) |

## 5. Without Docker
README **Option B** runs the DB in Docker and the apps natively. The older `scripts/dev.sh` launcher (PR #63) is waiting on the client's decision on whether to keep a no-Docker path.

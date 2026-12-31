# Performance baseline: Phase 0 (issue #11)

> The **before** numbers for DealFlow 2.0. Phase 1+ targets are compared against this file.
> Code: `main` @ `94da315`, measured 2026-12-06 on a local machine (Apple Silicon, macOS 26), with all services on localhost.
> **Do not edit these numbers later.** Add new runs as new files (e.g. `phase1.md`) using the same commands.

## Results

### `GET /api/listings/` (7 listings, Django + gunicorn 2 workers + Postgres 16)

| Load | Requests | p50 | p90 | p95 | p99 | max | Throughput | Errors |
|---|---|---|---|---|---|---|---|---|
| 1 VU (sequential) | 300 | **4.28 ms** | 13.78 ms | **17.75 ms** | 32.69 ms | 42.4 ms | 137 req/s | 0% |
| 10 VUs (concurrent) | 1000 | **20.77 ms** | 32.76 ms | **50.04 ms** | 88.89 ms | 187.8 ms | 386 req/s | 0% |

Payload: the full inventory, unpaginated (7 objects ≈ 2.4 kB). Latency and size grow linearly with listing count.

### `POST /api/ai/chat/`

| Load | Requests | p50 | p95 | Tokens/request |
|---|---|---|---|---|
| 1 VU | 30 (4 fixed prompts, rotating) | not measured yet | not measured yet | not measured yet |

⏳ **Not measured yet**: this needs a `GROQ_API_KEY` (see "Open item" at the end). The command is ready below. Expect Groq to dominate this number: the request does Django `Listing.objects.all()`, then Flask Semantic Router, then a Groq completion (`GROQ_MODEL`, default `openai/gpt-oss-120b`; the original `llama-3.3-70b` was retired, #45) with the **whole inventory** in the prompt.

### Frontend: Lighthouse 12.6.1, home page `/`, production build (`vite build` + `vite preview`), median of 3 runs

| Preset | Performance | Accessibility | Best practices | SEO | FCP | LCP | TBT | CLS | Speed Index |
|---|---|---|---|---|---|---|---|---|---|
| Mobile (default throttling) | **100** | 100 | 100 | 83 | 1.36 s | 1.51 s | 0 ms | 0 | 1.36 s |
| Desktop | **100** | 100 | 100 | 83 | 0.33 s | 0.37 s | 0 ms | 0 | 0.33 s |

Bundle: JS 279.9 kB (91.4 kB gzip), CSS 18.0 kB (4.2 kB gzip).
SEO failures: `meta-description` and `robots-txt` are missing.

⚠️ **Caveat: these scores are optimistic.** Listing images did **not** load during the runs: with no Cloudinary credentials, the image URLs resolved to local `/media/` files that are not in the repo. So the LCP element was the `<h1>`, not a product image. With real images, LCP and Performance will be worse. The README claim "Page Speed 95%+" is therefore **not yet verified** for a page with real images. Re-measure against the deployed site once DevOps ships it (same command, with the prod URL).

## Environment and deviations from `main`

`main` does **not boot as committed**. To measure, two lines were patched **locally only** (not committed in this PR; the fix belongs to Backend Dev):
1. `backend/src/listings/views.py:2`: bare `import` → `import os` (regression from `6233020`).
2. `backend/src/core/settings.py`: appended Django's default `TEMPLATES` block (without it the system check fails with `admin.E403`).

Other notes:
- `backend/pyproject.toml` lacks deps that `requirements.txt` has (e.g. `dj-database-url`), so deps were installed from `requirements.txt`.
- Data: `backend/listings_backup.json` (7 listings) loaded into a throwaway Postgres 16 container, with one owner user (id 2).
- `DEBUG=False`. On macOS, gunicorn needs `OBJC_DISABLE_INITIALIZE_FORK_SAFETY=YES` (a known fork-safety crash, not a DealFlow bug).
- Tools: k6 (`brew install k6`), Lighthouse `12.6.1` and Newman `6.2.1` via `npx`, headless Chrome.

## How to reproduce

```bash
# 0. From the repo root on the commit under test
# --- Database (throwaway) ---
docker run -d --name dealflow-baseline-pg -e POSTGRES_PASSWORD=pg -e POSTGRES_DB=dealflow_db -p 55432:5432 postgres:16
export DATABASE_URL=postgres://postgres:pg@localhost:55432/dealflow_db DEBUG=False

# --- Backend ---
cd backend
uv venv && uv pip install -r requirements.txt
# (baseline only) apply the two local patches listed above
uv run --no-sync python manage.py migrate
uv run --no-sync python manage.py shell -c "from django.contrib.auth.models import User; User.objects.create_user(id=2, username='baseline', password='baseline-pass-123', email='b@example.com')"
uv run --no-sync python manage.py loaddata listings_backup.json
OBJC_DISABLE_INITIALIZE_FORK_SAFETY=YES uv run --no-sync gunicorn src.core.wsgi:application -b 127.0.0.1:8000 -w 2 &
cd ..

# --- AI service (needed for chat only) ---
cd ai_service && uv sync && GROQ_API_KEY=... uv run python app.py &   # listens on :5001
cd ..

# --- Latency (k6) ---
k6 run -e TARGET=listings -e VUS=1  -e ITER=300  Docs/metrics/scripts/latency.js
k6 run -e TARGET=listings -e VUS=10 -e ITER=1000 Docs/metrics/scripts/latency.js
k6 run -e TARGET=chat     -e VUS=1  -e ITER=30   Docs/metrics/scripts/latency.js   # sequential: avoids Groq rate limits
# Read p50 = "med" and p95 = "p(95)" from the http_req_duration line.

# --- Lighthouse ---
cd frontend && npm ci && npm run build && npx vite preview --port 4173 --strictPort &
cd ..
for i in 1 2 3; do
  npx -y lighthouse@12.6.1 http://localhost:4173/ --quiet --chrome-flags="--headless=new" --output=json --output-path=lh-mobile-$i.json
  npx -y lighthouse@12.6.1 http://localhost:4173/ --preset=desktop --quiet --chrome-flags="--headless=new" --output=json --output-path=lh-desktop-$i.json
done
# Report the median of the 3 runs per preset.

# --- API contract check (Postman/Newman) ---
npx -y newman@6.2.1 run Docs/postman/DealFlow-baseline.postman_collection.json \
  -e Docs/postman/DealFlow-local.postman_environment.json
# Baseline result: Auth + Listings = 12 requests, 13 assertions, 0 failures.

# --- Cleanup ---
docker rm -f dealflow-baseline-pg
```

## Open item
- [ ] Chat p50/p95 and tokens/request: **not measured yet** (client decision 2026-12-23: continue without it; the key can be exported in the Docs-Perf pane later). Tokens/request will be read from Groq's `usage` field (prompt + completion), logged during the k6 chat run.

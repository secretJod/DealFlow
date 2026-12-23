# Production deploy runbook: DealFlow on Render + Neon

**Status:** prepared, not executed. **Nothing in this runbook runs until the client says "go".**
Only DevOps deploys. Config: [`render.yaml`](../../render.yaml) · variables: [ENV.md](ENV.md) ·
go/no-go checklist: `Docs/PROD_READINESS.md` (PR #88).

## 0. Who does what

| Step | Owner |
|---|---|
| Approve and merge PRs (in the order of §1), say "go" | **Client** |
| Provide accounts/secrets: Render, Neon, Groq, Cloudinary, Tavily, domain DNS | **Client** |
| Neon prep, Render blueprint, env vars, deploy, backfill, rollback | **DevOps** |
| Smoke test (§5) and sign-off | **QA Tester** (DevOps runs the curl checks) |
| Fix blockers found during deploy | Backend Dev / Frontend Dev / Architect (by area) |
| Release notes, measured post-deploy metrics | Docs & Perf |

Communication: DevOps posts each step in its pane and logs it in `Agents/Discussion.md`
(`### [date] DevOps — deploy`). Any 🔴 failure → stop, follow §6, tell the client.

## 1. Pre-flight (day before / morning of)

1. **CI green on `main`.** Merge order (client), each one green before the next:
   1. #48 frontend lint (unblocks the frontend job) → #51 or #55 test discovery (only one of them, they overlap) → #70 semantic-router CVE
   2. Prod hardening: #93 (STORAGES, gunicorn, security headers) → #90/#92 health endpoints → #94 throttle → #96 upload validation → #95 logging → #91 owner permission
   3. Phase 1 features: #64 embeddings → #65 search → #62 RAG → #75 citations/timeout → #72 router → #68 conversations, plus the frontend PRs
   4. **#85 (this PR):** `render.yaml`, AI service gunicorn Dockerfile, these docs
2. `Docs/PROD_READINESS.md`: every 🔴 is ✅ (QA + Architect sign).
3. Accounts and secrets received from the client (see §9). Nothing is pasted into chat or git.
4. Local check of the release commit: `docker compose config`, then `make dev` smoke (§5 against localhost).

## 2. Neon (database)

Done by DevOps in the Neon console / SQL editor on the **production branch**:

1. **Region:** the project region must match `region:` in `render.yaml` (default `singapore`). Latency between services and the DB matters.
2. **pgvector:**
   ```sql
   CREATE EXTENSION IF NOT EXISTS vector;          -- migration 0003 also does this
   SELECT extversion FROM pg_extension WHERE extname = 'vector';   -- expect a row (0.7+ for HNSW)
   ```
3. **Two connection strings** (Neon → Connect):
   - *Pooled* (host has `-pooler`) → `DATABASE_URL`. The app uses it (PgBouncer, transaction mode).
   - *Direct* → `DATABASE_URL_DIRECT`. Only `preDeployCommand` uses it for migrations (DDL and locks need a real session).
   - Both with `?sslmode=require`.
   - Caveat: pooled transaction mode breaks server-side cursors (`QuerySet.iterator()`). No code uses them today. If someone adds them, set `DISABLE_SERVER_SIDE_CURSORS` in `DATABASES`.
4. **Snapshot before the first migrate:** Neon → Branches → production → *Create snapshot*, name `pre-launch-YYYY-MM-DD` (launch day). Note the PITR window of the plan (Free 24 h; Launch 7 d).
5. **Autosuspend:** OK to keep. Django health checks reconnect (`conn_health_checks=True`). The first request after a suspend is ~0.5–1 s slower.

## 3. Render (first deploy)

1. Render → *New → Blueprint* → repo `secretJod/DealFlow`, branch `main` → it reads `render.yaml`.
2. Fill every `sync: false` variable ([ENV.md](ENV.md)). For the two internal URLs:
   1. Apply once with `FLASK_AI_URL` / `DJANGO_URL` empty.
   2. Copy each service's **Internal Address** (Render dashboard → service → Connect → Internal).
   3. Set `FLASK_AI_URL=http://<ai-internal>:5001/chat` and `DJANGO_URL=http://<backend-internal>:8000`.
   4. Manually deploy both services.
3. Plans: backend **standard** (2 GB), AI **standard** (2 GB), frontend static (free). Workspace plan per client decision (§8).
4. **Deploy order** (autoDeploy is off, so all deploys are manual):
   1. **AI service**: image build bakes the models and CPU torch (first build ~8–12 min). Wait for `/health` = 200.
   2. **Backend**: `preDeployCommand` runs `migrate` on the direct URL. If it fails, the deploy stops and the old version keeps serving. Wait for `/api/health/` = 200.
   3. **Frontend**: set `VITE_API_URL` first (it's baked in at build).
5. Set `DJANGO_ALLOWED_HOSTS` / `CORS_ALLOWED_ORIGINS` to the real domains, then redeploy the backend if they changed.
6. Custom domains (optional): add them in Render, create the DNS records, wait for the certificate, then update the three variables above.
7. Admin user: Render → backend → Shell → `python manage.py createsuperuser` (strong password, stored in the client's password manager).

## 4. Data: embeddings backfill (`embed_listings`, after #64 is merged)

Search and RAG return nothing for listings without an embedding.

1. If the catalogue needs seed data (client decision): `python manage.py loaddata …` or `seed_listings` (#61).
2. Render → backend → Shell:
   ```bash
   python manage.py embed_listings --batch-size 64      # idempotent: skips up-to-date rows
   ```
   - It runs on the backend instance (CPU, bge-small). Expect roughly a minute per few hundred listings. Our ~200 listings take well under 5 min.
   - It's safe to re-run. `--force` re-embeds everything (only after changing `EMBEDDING_MODEL`).
3. Verify in the Neon SQL editor:
   ```sql
   SELECT (SELECT count(*) FROM listings_listing)           AS listings,
          (SELECT count(*) FROM listings_listingembedding)  AS embeddings;   -- should be equal
   ```
   Then run a search smoke check (§5 step 4).
4. From then on, new and edited listings are embedded on save (`EMBEDDINGS_ON_SAVE=True`, in the background).

## 5. Smoke tests (right after deploy, then QA's full script)

Replace the hosts. Every line must pass. ❌ on any 🔴 line → §6.

| # | Check | Command / action | Expect |
|---|---|---|---|
| 🔴1 | AI health | `curl -fsS https://<ai>/health` | 200, re-ranker `ready` (or `loading` for ≤2 min) |
| 🔴2 | Backend health | `curl -fsS https://<api>/api/health/` | 200, DB ok |
| 🔴3 | Listings API | `curl -fsS https://<api>/api/listings/ \| head -c 300` | JSON list |
| 🔴4 | Search (after §4) | `curl -fsS "https://<api>/api/search?q=iphone"` | Non-empty results |
| 🔴5 | Frontend + SPA rewrite | open `https://<web>/` and a deep link like `https://<web>/login`, then reload | Page renders, no 404 |
| 🔴6 | CORS | in the browser devtools on `<web>`: no CORS errors on API calls | |
| 🔴7 | Auth | register → login → token works | 200s |
| 🔴8 | Upload | create a listing with an image → image URL is `res.cloudinary.com/...` | Not `/media/` |
| 🔴9 | Chat | product question, sell question, policy question | Answers with listing cards. p95 under the Phase 0 baseline |
| 10 | Seller assistant (when merged) | "Help me sell" → proposal with sources. Check the Tavily dashboard: ≤3 credits used | |
| 11 | Security headers | `curl -sI https://<api>/api/listings/` | HSTS, nosniff, no `Server: WSGIServer` |
| 12 | Debug off | `curl -s https://<api>/does-not-exist` | Plain 404, no Django debug page |
| 13 | Permissions | user B can't edit or delete user A's listing | 403 |

QA then runs the full case list (`qa/test-cases`, PR #97) and signs off in Discussion.md.

## 6. Rollback

**Triggers** (any one): a 🔴 smoke test fails and can't be fixed in 15 min · 5xx rate above 2 % for 5 min · data corruption · a security issue.

| What broke | Action | Time |
|---|---|---|
| Bad code, DB fine | Render → service → *Deploys* → previous good deploy → **Rollback**. Each service on its own (frontend is independent). | ~2 min |
| Bad env var | Fix the variable → *Save* (Render restarts) or *Manual Deploy*. | ~2 min |
| Migration failed in `preDeployCommand` | Nothing to do: the deploy aborted and the old version is still live. Fix forward. | 0 |
| Migration ran but broke data/schema | 1. Put the backend in maintenance (scale to 0 or suspend). 2. Neon: restore the production branch from snapshot `pre-launch-…` (or PITR to just before the deploy). 3. Point `DATABASE_URL` / `_DIRECT` at it if Neon created a new branch. 4. Roll the backend back to the previous deploy. 5. Resume. ⚠️ Data written after the snapshot is lost, so export it first if possible. | 10–20 min |
| AI service OOM / crash loop | Roll back the AI deploy. Chat degrades to the friendly error; the rest of the site keeps working. | ~2 min |
| Leaked secret | Rotate it at the provider (Groq/Cloudinary/Tavily/Neon), update Render, redeploy. `DJANGO_SECRET_KEY` rotation logs all users out. | 5–10 min |

After any rollback: post in Discussion.md (what, when, why), open an issue, and only re-deploy with client approval.

## 7. After go-live

- Watch for 30 min: Render metrics (memory below 1.6 GB of 2 GB on both Python services), logs (JSON, #95), 5xx.
- Render alerts: deploy failed, health check failed, memory above 90 %.
- Docs & Perf: re-measure p50/p95 chat latency and page speed against `Docs/metrics/baseline.md`.
- Re-enable `autoDeploy` only if the client asks (currently every production change is a manual DevOps deploy).

## 8. Monthly cost (as of 2026-12-23, check before approving)

| Item | Plan | Cost |
|---|---|---|
| Render backend | standard, 1 CPU / 2 GB | $25 |
| Render AI service | standard, 1 CPU / 2 GB | $25 |
| Render frontend | static site | $0 |
| Render workspace | Hobby $0 or Pro $25 (client choice: Pro adds team access, previews, autoscaling) | $0–25 |
| Neon | Free (0.5 GB, 24 h PITR) or Launch (7 d PITR) | client choice |
| Groq | pay per token, about 2 LLM calls per chat. **Set a monthly spend limit** in the Groq console | usage |
| Cloudinary | Free tier is enough at launch | $0 |
| Tavily | Free "Researcher", 1,000 credits/month | $0 |
| **Total fixed** | | **≈ $50–75 / month** + Groq usage (+ Neon if paid) |

### Search API (Tavily): cost and rate limits
- **Credits:** `basic` search = 1 credit, `advanced` = 2. We use `basic` (`TAVILY_SEARCH_DEPTH`).
- **Free plan:** 1,000 credits/month, no card. Our cap `SEARCH_MONTHLY_LIMIT=900` (backend; counted in the Django DB, so it survives restarts) leaves a 10 % margin. When it's reached, the research node falls back to **DealFlow comparables only** (no outage, slightly weaker price ranges).
- **Budget per research attempt:** the code makes 2 calls (used + new price), capped at 3 (`SEARCH_MAX_CALLS_PER_ATTEMPT`), with ≤3 attempts per listing. When ≥`COMPARABLES_ENOUGH` (5) DealFlow comparables exist, no web call is made. Worst case 6 credits per listing, so 900 credits ≈ **150 listings/month** with every retry used, or **450 single attempts**. The 24 h cache (`SEARCH_CACHE_TTL_HOURS`) makes repeat queries free.
- **Rate limit:** 100 requests/min on the free plan (1,000 with pay-as-you-go), shared by all keys of the account. Over the limit → `429` with `Retry-After`. The provider must honour it and fall back to comparables, not retry in a loop.
- **Monitoring:** Tavily dashboard usage. DevOps checks weekly. At ≥80 % (720 credits) before the 20th of the month, flag it to the client.
- **Going paid is a client (money) decision.** Check current pay-as-you-go/plan prices on tavily.com/pricing at that time. Our code needs no change, only a higher `SEARCH_MONTHLY_LIMIT`.
- Not used: Google Custom Search JSON API (closed to new customers, shuts down 2027-01-01). Brave/Exa/Serper are possible future providers behind the same `SearchProvider` interface.

## 9. What DevOps needs from the client on deploy day

See the "QUESTION FOR CLIENT" in the DevOps pane / Discussion.md. Summary: Render account access, Neon project (region, both URLs), Groq key + spend limit, Cloudinary credentials, Tavily key, domain/DNS access, Render workspace plan choice, seed-data decision, superuser owner.

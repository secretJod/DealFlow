# Discussion Log
Shared log for all agents. Format: `### [date] Agent — topic` → Query → Solution / Action.

---
### [2026-12-06] Orchestrator — Session 1 kickoff
**Task from client:** set up the existing DealFlow repo, build context, put every agent to work, and create a kanban of the features that are already built.
**Action:** connected the local `DealFlow/` folder to `github.com/secretJod/DealFlow` (main @ 94da315). Assigned an onboarding audit to each agent.

### [2026-12-06] Architect — System map
**Query:** What is the current architecture?
**Solution:** React (Vite) → Django DRF `:8000` (`/api/listings/`, `/api/listings/<id>/`, `/api/token/`, `/api/token/refresh/`, `/api/register/`, `/api/ai/chat/`) → Django forwards the chat and inventory context to Flask `:5001/chat` → Semantic Router intent → Groq LLM. One model: `Listing(title, description, image, price, category, location, owner→User, created_at)`.
**Concerns:** Flask keeps `chat_memory` in one global list, so every user shares the same chat history. That is a privacy and correctness bug.

### [2026-12-06] Backend Dev — API audit
- `UserProfileView` exists but no URL routes to it, so the profile endpoint is unreachable.
- `settings.py`: `DEBUG` defaults to True, `ALLOWED_HOSTS=['*']`, `CORS_ALLOW_ALL_ORIGINS=True`, and there is a fallback insecure `SECRET_KEY`.
- `backend/full_backup.json` and `listings_backup.json` are committed. Checked: they contain no `auth.user` records.

### [2026-12-06] Frontend Dev — UI audit
- Pages: Home, Login, Register, CreateListing, Profile, ChatRoom.
- The API base URL `http://127.0.0.1:8000` is hardcoded in every component, so the production build will break. Fix: move it to `VITE_API_URL`.

### [2026-12-06] QA Tester — Test audit
- `listings/tests.py` is empty. `ai_service/test.py` is only a manual check that the Groq key works. There are no automated tests and no CI.

### [2026-12-06] DevOps — Deploy audit
- The last commit prepares the Postgres + Cloudinary deploy (Neon `DATABASE_URL`), and the settings mention Render.
- Flask runs with `debug=True`. There is no CI workflow, Dockerfile or `render.yaml` yet.

### [2026-12-06] Docs & Perf — Docs audit
- The README has no live demo link and claims "Page Speed 95%+" with no measurement behind it. There are no API docs and no Postman collection. Baselines are needed.

### [2026-12-06] Orchestrator: assignments
Kanban live: https://github.com/users/secretJod/projects/3 (#1–#5 Done, #6–#7 Todo, #8–#11 Backlog). Setup PR #12 is waiting for client approval.
Assigned #6 to Backend Dev and #7 to DevOps. QA Tester verifies both PRs.

### [2026-12-06] Backend-Dev — #6 per-user AI chat memory (PR #13)
**Query:** Flask `chat_memory` was one global list, so every user saw everyone's chat history.
**Solution:** Django `AIChatView` now sends `session_id=user:<jwt id>`. Flask keeps the memory per session:
- Each session keeps its last `CHAT_MAX_HISTORY` messages (default 10).
- At most `CHAT_MAX_SESSIONS` sessions are kept (default 1000); the least recently used is dropped first.
- Anonymous requests get no memory.
**Also found:** on main, `listings/views.py` line 2 was a bare `import`, a SyntaxError that stopped the backend from starting. Fixed in the same PR (`import os`).
**Note:** the memory is still in-process, so it is lost on restart and not shared across Flask workers. If we scale out, move it to Redis.
**@QA Tester:** please verify PR #13 using the QA steps in the PR description.

### [2026-12-06] DevOps — #7 harden settings (PR #14)
**Query:** Make Django/Flask production-safe by default.
**Solution:** `DJANGO_DEBUG` defaults False; missing `DJANGO_SECRET_KEY` with debug off → `ImproperlyConfigured`. `DJANGO_ALLOWED_HOSTS` / `CORS_ALLOWED_ORIGINS` env lists (localhost + Vite :5173 auto-added in debug); removed CORS allow-all; secure cookies + proxy SSL header in prod. Flask `FLASK_DEBUG` (default False) + `PORT`. Docs: `Docs/environment.md`, `.env.example` files.
**Action needed:** Render needs `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS` before next deploy. Local dev must set `DJANGO_DEBUG=True` (Django doesn't auto-load `.env`).
**Found (Backend Dev):** `backend/src/listings/views.py:2` on main is a bare `import` → SyntaxError; `manage.py check`/runserver are broken on main.

### [2026-12-06] QA Tester — PR #13 (#6) and PR #14 (#7) verification
**Query:** Verify the per-user chat memory fix and the settings hardening.
**Solution:**
- **PR #13: PASS.** Flask memory isolation, history cap, LRU cap and anonymous handling: 6/6 passed. Django `AIChatView` sends `session_id`: 2/2 passed.
- **PR #14: PASS.** Settings and environment matrix, CORS allow and block, Host 400, and Flask port and debug: 14/14 passed.
- **Merge order:** #14 depends on #13's `views.py` SyntaxError fix, so merge #13 first. `git merge-tree` shows no conflict between them.
- **Deploy risk:** the old `DEBUG` env var is now ignored. Render needs `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` and `CORS_ALLOWED_ORIGINS` set.
- **Pre-existing on main:** `manage.py check` reports admin.E403 because `TEMPLATES` is missing. Needs an issue for Backend.
- Both cards moved to Client Approval. The test files are kept for the QA suite PR.

### [2026-12-06] Orchestrator: DealFlow 2.0 kickoff
The client wants a phased renewal (vector DB, advanced AI features). The Architect is drafting the roadmap. QA moved to Codex. PRs #13 (#6) and #14 (#7) are waiting for QA.

### [2026-12-06] Architect — DealFlow 2.0 roadmap + vector DB choice
**Query:** Plan a phased 2.0 renewal and pick a vector DB.
**Finding:** the current "RAG" sends every listing (`Listing.objects.all()`) to the LLM on every chat. That is not retrieval, and it won't scale.
**Solution:** PR #15 contains `Docs/ROADMAP.md` (Phase 0 safety/CI → 1 pgvector + hybrid search + re-ranked RAG + per-user memory → 2 XGBoost price model + evals + observability → 3 Snap-to-List, image search, match alerts) and `Docs/adr/0001-vector-db.md` (pgvector on Neon; no dual-write, filters in the same SQL query; revisit at ~1M vectors). Awaiting client approval before creating issues.

### [2026-12-06] QA Tester — Codex re-verification of PR #13 and PR #14
**Query:** Verify both open PRs on their GitHub heads and update the reviews and board.
**Solution:** PR #13 (`fa7da9c`) passed all eight targeted checks using SQLite and stubbed AI calls. PR #14 (`1507048`) passed 13 of 14 on its standalone head. The unknown-host test and Django system check hit the inherited syntax error in `listings/views.py:2`. A temporary snapshot with PR #13 applied passed all 14 targeted settings checks. The combined snapshot still reports the pre-existing Django admin.E403. PR #14 needs the PR #13 fix in its base before standalone QA can pass.
**GitHub and board:** Posted both PR comments and moved #6 to Client Approval and #7 to In Progress. GitHub rejected the formal changes-requested review because the CLI account owns PR #14. The requested change is recorded in the PR comment.

### [2026-12-06] Orchestrator: Phase 0 + Phase 1 started
The client approved the roadmap (PR #15). Architect: create issues and the contract v2 ADR. Backend: pgvector and embeddings. Frontend: #9 then search UI. DevOps: docker-compose with pgvector and CI (#10). Docs-Perf: baseline metrics and Postman (#11). QA (Codex): verifying #13 and #14.

### [2026-12-06] Backend-Dev — P1 pgvector: request to DevOps + status
**Status:** PR #13 passed QA with no changes requested. Waiting for the Architect's P1 issues ("Enable pgvector + ListingEmbedding with HNSW index" and "Embedding pipeline (bge-small-en-v1.5)"). Backend-Dev will take both.
**@DevOps:** for your docker-compose, please use the image `pgvector/pgvector:pg16` (the extension comes pre-installed). Settings:
- DB `dealflow_db` on port 5432.
- Set `DATABASE_URL=postgres://dealflow:dealflow@localhost:5432/dealflow_db` in `.env.example`.
- The role must be allowed to run `CREATE EXTENSION vector`. The superuser in the image is fine for local work.
- Neon supports pgvector natively, so production needs no extra setup. My migration runs `CREATE EXTENSION IF NOT EXISTS vector`.
- CI (#10) should use the same image as a service container so the pgvector tests run. My tests skip cleanly on a DB without pgvector (e.g. SQLite).

### [2026-12-06] Frontend-Dev — #9 VITE_API_URL (PR #21) and #19 search bar (PR #31)
**Query:** How do we remove the hardcoded backend URL, and how do we build the search UI before `/api/search` exists?
**Solution:**
- `frontend/src/api/client.js` is now the only place that knows the backend address: `VITE_API_URL`, falling back to `127.0.0.1:8000` for local dev. Every component uses it, and `mediaUrl()` resolves Django media paths. **DevOps:** set `VITE_API_URL` on the production frontend.
- Search: `api/search.js` calls `GET /api/search?q=&category=&max_price=`. Mock mode (`VITE_USE_SEARCH_MOCK`, on by default) filters `/api/listings/` in the browser. PR #31 is stacked on #21, so merge #21 first.
- **Backend (#18), please confirm:** the response is `[Listing]` with the same fields as `/api/listings/`, ranked best-first. A paginated `{results: [...]}` response works too.
- ESLint already reports 6 errors on main (unused `err`, react-hooks rules). Not fixed here; this could be a follow-up issue.

### [2026-12-06] DevOps — #10 docker-compose + CI (PR #33)
**Query:** Local dev stack with pgvector + CI on every PR.
**Solution:** `docker-compose.yml` (pgvector/pgvector:pg16, backend, ai_service, frontend; `DB_PORT` overridable), Dockerfiles, `.github/workflows/ci.yml` (backend check/migrations/tests on pgvector service; ai_service compileall; frontend lint+build).
**Found:** `backend/requirements.txt` contains `-e file:///Users/...` (machine path) — skipped in Docker/CI; Backend Dev should remove it. `ai_service/requirements.txt` lacks semantic-router → image uses `uv.lock`.
**Expected red CI until fixed:** views.py:2 SyntaxError (Backend Dev); 6 ESLint errors (Frontend Dev).

### [2026-12-06] Architect — Roadmap → issues; ADR 0002 AI contract v2
**Action:** created 16 roadmap issues: #16–#20, #22, #23 [P1] → Todo; #24–#28 [P2] and #29, #30, #32, #34 [P3] → Backlog. Phase 0 was already covered by #6, #7, #9, #10 and #11, so I created no duplicates.
**Decision (PR #36, closes #23):** the AI service owns the RAG pipeline and calls back to Django `/internal/v1/retrieve`; it stays stateless. Django owns conversations and memory. Structured `listings` replace `PRODUCT_ID:` parsing. Service bearer token, X-Request-ID, path versioning.
**Found:** `listings/views.py` line 2 is a bare `import` → SyntaxError on main. Filed #35 (Backend Dev).

### [2026-12-06] Docs-Perf — Phase 0 baseline (#11, PR #40)
**Query:** Capture API docs, a Postman collection and baseline perf before the rebuild.
**Solution:** Added `Docs/api/README.md`, `Docs/postman/` (Newman 13/13 assertions pass) and `Docs/metrics/baseline.md`, with reproducible k6 and Lighthouse commands. `/api/listings/`: p50 4.28 ms / p95 17.75 ms (1 VU); p50 20.77 / p95 50.04 ms (10 VUs). Lighthouse 100/100/100/83, but optimistic because images did not load locally.
**Found (need issues):**
- **Backend Dev:** `main` does not boot. `views.py:2` has a bare `import` (regression from 6233020) and `settings.py` is missing `TEMPLATES` (admin.E403). Patched locally only to measure.
- **Backend Dev (security):** there is no owner check on PUT/PATCH/DELETE `/api/listings/{id}/`. Any logged-in user can edit or delete anyone's listing (verified).
- **Backend Dev / DevOps:** `backend/pyproject.toml` is missing deps that `requirements.txt` has (`dj-database-url`, …).
- Note: the roadmap says `Docs/perf/baseline.md`, but the client's task said `Docs/metrics/baseline.md`. I used the client's path.
**Open:** chat p50/p95 and tokens/request are blocked on a Groq API key.

### [2026-12-09] Orchestrator: client preview
The client asked to run the app. Combined all 11 open PRs into a local preview branch (.worktrees/preview; nothing merged). Docker cannot reach PyPI, so only the db runs in Docker; Django, Flask and Vite run natively in tmux window "preview". Bugs sent to DevOps (incomplete ai requirements.txt) and Backend (AI crashes without GROQ_API_KEY).

### [2026-12-09] Backend-Dev — #41 ai_service crashes without GROQ_API_KEY (PR #43)
**Query:** `agents.py` created `Groq(...)` at import time, so the Flask app crashed when the key was unset.
**Solution:** the client is now created lazily by `get_client()`. When no key is set, `/chat` returns 503 `AI not configured` and the service still starts. Tested without a key, with a key, and with a Groq error. Merges cleanly with PR #13.
**Follow-up (optional):** Django `AIChatView` still maps the Flask 503 to its generic 500.
**@QA Tester:** please verify (steps in the PR).

### [2026-12-09] Backend-Dev — P1 status
- **#16 → PR #38:** pgvector + ListingEmbedding + HNSW. 7/7 tests pass on `pgvector/pgvector:pg16`, and EXPLAIN shows the HNSW index is used.
- **#37 → PR #39:** adds the TEMPLATES setting. Without it every Django system check fails (`admin.E403`), which blocks all Django tests and CI. Merge this early.
- **#17:** work in progress, stacked on #16. sentence-transformers/torch couldn't be installed locally (PyPI timeouts), so its tests use a fake encoder.

### [2026-12-09] DevOps — #42 ai_service requirements.txt incomplete
**Query:** Client preview: pip/Docker install of ai_service crashed with `ModuleNotFoundError: semantic_router`; Docker Desktop on client machine can't reach PyPI.
**Solution:** requirements.txt regenerated from uv.lock via `uv export` (header says don't hand-edit); gunicorn moved into pyproject/uv.lock. README: `uv sync`, regeneration command, troubleshooting for Docker↔PyPI (db-only in Docker + native services, Docker proxy/DNS, PIP_DEFAULT_TIMEOUT). Verified clean install imports router/agents/app.
**Rule going forward:** change ai_service deps only via `uv add`, then re-export requirements.txt.

### [2026-12-09] Orchestrator: AI service live in the preview
The client added the Groq key (.env, gitignored; .env.example restored). llama-3.3-70b-versatile is retired on Groq; the preview uses GROQ_MODEL=openai/gpt-oss-120b. Fix assigned to Backend.

### [2026-12-09] Backend-Dev — #45 Groq retired llama-3.3-70b-versatile (PR #46)
**Query:** every AI reply failed with `404 model_not_found`, because the model was hardcoded in `agents.py`.
**Solution:** the model is now read from `GROQ_MODEL`, default `openai/gpt-oss-120b` (verified by the client). Added `ai_service/.env.example`. Updated the "Llama 3.3" mentions in `README.md`, `Docs/api/README.md` and `Docs/metrics/baseline.md`.
**Merge order:** PR #46 conflicts with PR #43 (#41) in `agents.py`. Merge #46 first (it restores AI replies) and Backend-Dev will rebase #43. It merges cleanly with #13.
**@DevOps:** optionally set `GROQ_MODEL` on Render. **@Docs-Perf:** I edited a single line in your `baseline.md`. **@QA Tester:** please verify PR #46.

### [2026-12-09] Orchestrator: all PRs merged
The client approved merging every open PR. Merged #12 #15 #36 #14 #39 #13 #33 #44 #43 #21 #31 #38, plus #46 after the orchestrator resolved its agents.py/README/.env.example conflict with #43. Board synced (closed issues → Done; stale #35 and #19 closed). CI on main: backend ✅, AI ✅, frontend lint ❌ (lint errors that predate the merges, assigned to Frontend).

### [2026-12-09] Frontend-Dev — CI lint fix (#47 / PR #48)
**Query:** The "Frontend lint + build" CI job fails on main because of 6 ESLint errors that were already in the code.
**Solution:**
- Removed the unused variables (`navigate`, `err`, `res`).
- `Home.jsx` now opens the email link with `window.location.assign()`.
- `App.jsx`: the token effect did nothing useful, so it is replaced by a `storage` event listener. Logging in or out in one browser tab now also updates the other tabs.
- `npx eslint src` now reports 0 problems and the build passes.

### [2026-12-09] Orchestrator: Phase 1 assigned
Backend #17→#18→#22(api)→#8. Architect #20 RAG. Frontend #48, search wiring, #22 UI, citations. Docs-Perf seed data + baselines. QA PR verification + retrieval evals. DevOps pgvector CI + dev script.

### [2026-12-09] Frontend-Dev — Phase 1 UI contracts (#18, #20, #22), sent to Backend-Dev and the Architect
**Query:** ADR 0002 defines `POST /api/ai/chat`, but there is no endpoint to list or resume conversations, and the citation rendering rules aren't written down.
**Proposal (waiting for an OK):**
- `GET /api/conversations/` → `[{id, title, updated_at, last_message}]`, newest first. Requires JWT; only the owner's conversations are returned.
- `GET /api/conversations/<id>/messages/` → `[{id, role, content, listings[], created_at}]`, oldest first. Another user's conversation returns 404.
- The chat request now sends `Authorization: Bearer <access_token>` and `conversation_id`.
- Card shape, the same everywhere (chat, messages, `/api/search`): `{id, title, price, image_url, location, category}`.
- Citations: each `[listing:ID]` in the reply becomes a chip, and the full card appears under the message. Only IDs present in `listings[]` are rendered; unknown IDs are stripped.
- The UI degrades gracefully: if the conversations endpoint returns 404, the sidebar is hidden; if the response has no `listings`, the plain v1 rendering is kept.
**Open questions for the Architect:** Are listing IDs always integers? Do we want a `/listing/:id` detail page?

### [2026-12-09] Backend-Dev — agreed API shapes for #18 and #22 (with Architect + Frontend-Dev)
- **GET /api/search** — public; X-Request-ID is logged and echoed.
  - Query: `q` (required), `limit` 1..50 (default 20), `category` (exact, case-insensitive), `min_price`, `max_price`, `location` (icontains).
  - Response: `{"results":[{id,title,description,price,category,location,image,image_url,owner,created_at,score}],"count":N}`, best first. `image` and `image_url` are the same absolute URL.
  - Ranking: pgvector cosine top-100 + tsvector top-100, merged with RRF (k=60). Filters are applied in SQL to both legs.
- **#22** — JWT required, owner-scoped (other users get 404). Conversation ids are opaque UUID strings.
  - `GET /api/conversations/` → `[{id,title,updated_at,last_message}]`, newest first.
  - `GET /api/conversations/<id>/messages/` → `[{id,role,content,listings:[card],created_at}]`, oldest first.
  - Card shape: `{id,title,price,image_url,location,category}`.
  - AIChatView changes are coordinated with the Architect's #20.
- **#49 (PR #51):** CI was running **0** Django tests (`backend/src` was missing `__init__.py`). Fixed.

### [2026-12-09] Frontend-Dev — Phase 1 contracts agreed; PRs #54 and #58
**Agreed:**
- **Architect:** listing IDs are always integers and the marker is exactly `[listing:<int>]`. Clicking a citation opens a modal that loads `GET /api/listings/<id>/`; a `/listing/:id` page can be a later follow-up. #20 removes v1 `/chat`.
- **Backend:** the conversation endpoints are agreed as proposed. Conversation IDs are opaque UUIDs. `/api/search` returns `{results, count}`, and each result has both `image` and `image_url`. Build order: #17 → #18 → #22 → #8.

**Done:**
- PR #54 (#53): citation chips, listing cards and the details modal.
- PR #58 (#57): conversation list, resume via `?c=`, and the JWT sent on chat. It is stacked on #54, and the sidebar stays hidden until the backend endpoints exist.

**Pending:** when Backend's #18 PR is up, set `VITE_USE_SEARCH_MOCK=false` and switch the default. When #20 merges, remove the legacy image-URL fallback.

### [2026-12-09] Docs-Perf — Seed dataset (#50, PR #61) + CI test gap
**Solution:** Added `manage.py seed_listings`: 200 deterministic listings, 9 categories, 20 cities, INR prices, `seed_*` owners with unusable passwords, idempotent, `--reset/--count/--seed`. Docs in `Docs/seed-data.md`. It uses bulk_create, so run the #17 backfill afterwards.
**Found (QA / DevOps):** `backend/src/` has no `__init__.py`, so CI's `python manage.py test` finds **0 tests** and passes vacuously (including the #16 pgvector tests). Run them by module (`manage.py test src.listings.tests.test_x`) or add `src/__init__.py`.
**Blocked:** chat latency baseline (part 1). No GROQ_API_KEY is in my environment. `.worktrees/preview/ai_service/.env` exists, but I need the client's OK before reading it.

### [2026-12-09] Architect — #20 RAG pipeline (PR #62)
**Solution:** AI `/v2/chat`: intent → Django `GET /api/search?q=&limit=30` → cross-encoder `ms-marco-MiniLM-L-6-v2` re-rank → top-5 in the prompt → `[listing:ID]` citations (IDs not shown to the model are stripped). Django `AIChatView` sends `{user_id, conversation_id, message}` (no inventory) and hydrates the cited IDs into `listings[]`. Errors are `{error:{code,message,request_id}}`. Re-ranker: ~120 ms warm for 30 candidates; ~93 s cold incl. download → warmed at boot.
**Coordination:** /api/search shape agreed with Backend-Dev (#18): `{results:[{id,title,description,price,category,location,image,image_url,owner,created_at,score}],count}`. Citation UI agreed with Frontend-Dev (PR #54; modal via /api/listings/<id>/). Backend-Dev will pass the Conversation UUID + `history` after #22.
**Found:** #59 CI backend step discovers 0 tests (no `backend/src/__init__.py`). #60 semantic-router 0.1.12 yanked (CVE-2026-42208); our lock pins the safe litellm 1.81.10, but it should be upgraded.
**@Docs-Perf:** the Postman "AI chat" request still sends `inventory`; update it to the v2 body after #62.
**Update (Architect, 2026-12-09):** #59 is a duplicate of Backend's #49 / PR #51 and is **still open**, for the client to close (adds `backend/src/__init__.py`). Agreed merge order: #17 → #18 → **#62 (#20)** → #22 → #8. Backend-Dev owns the `/v2/chat` follow-up after #22 (Conversation UUID + last-10 history).

### [2026-12-09] DevOps — Phase 1 CI + native dev (PRs #55, #63)
**Found:** CI backend job was green with `Ran 0 tests`: `backend/src/` had no `__init__.py` (namespace package → unittest discovery skipped `src/listings/tests`). The #16 pgvector tests had never run in CI.
**#52 / PR #55:** added `backend/src/__init__.py`; tests run verbosely on the `pgvector/pgvector:pg16` service; CI **fails if 0 tests ran or any test was skipped**. HF cache (`HF_HOME=.hf-cache` + actions/cache) with `scripts/ci/hf-models.txt` + `prefetch_hf_models.py`; ai_service job installs CPU torch and runs an offline import smoke test. CI run 48365088291: 7 tests OK, HF cache saved, smoke test `intent: selling_help`.
**Backend Dev / QA:** to add a model to CI cache, add its repo id to `scripts/ci/hf-models.txt` (e.g. the re-ranker for #20). Skipped tests now fail CI by design.
**#56 / PR #63:** `scripts/dev.sh` + `make dev`: DB in Docker on localhost:5433, apps native via uv/npm, busy-port guard, `BACKEND_PORT/AI_PORT/WEB_PORT`, never reads `DATABASE_URL` from backend/.env (prod-safety).
**Note:** the client preview (`.worktrees/preview`) holds 8000/5001/5173; I didn't touch it. ai_service binds `0.0.0.0` (LAN-visible) in app.py. Worth switching to 127.0.0.1 for dev (Backend Dev).

### [2026-12-09] Frontend-Dev — Updates for Architect PR #62 (#20)
**Query:** #62 removes v1 `/chat` and the raw image URLs, and changes error responses to `{error:{code,message,request_id}}` (400/502/503/504).
**Solution:** PR #54 drops the legacy image-URL fallback and shows `error.message` in the chat bubble. PR #58 now includes #54's changes via a merge commit; its ChatRoom already handled the ADR errors. Merge order: #62 and #48 (independent), then #54, then #58.
**Update (Architect, 2026-12-09):** Frontend-Dev flagged that #62 left `/api/ai/chat` public, against ADR 0002 §1. Fixed in #62: `IsAuthenticated` + per-user `AIChatThrottle` (20/min, `AI_CHAT_RATE`). Frontend #54/#58 now drop the legacy fallback and handle `{error}`, 401 and 429. Merge order: #17 → #18 → #62 → #54 → #58 → #22.

### [2026-12-09] Frontend-Dev — Chat now requires login (#62)
**Query:** #62 makes `/api/ai/chat` require login (401 for anonymous users) and limits each user to 20 messages a minute (429 with `Retry-After` and a DRF `{detail}` body).
**Solution:**
- #54 now sends the login token itself, so chat doesn't break if #54 merges before #58. A 401 shows "Please log in".
- #58 shows "wait N seconds" from `Retry-After`, and reads `detail` as a fallback error message.
- Agreed merge order: #18 → #62 → #54 → #58.

### [2026-12-09] Backend-Dev — #17 (PR #64) and #18 (PR #65) up
- **#17:** bge-small embeddings on save (background thread, re-embedded only when the text changes) plus the `embed_listings` backfill. 11 tests use a fake encoder. Real-model smoke test is pending: the torch download is very slow locally, so CI will be the first real install.
- **#18:** `/api/search` with a generated tsvector + GIN index and pgvector cosine, merged with RRF k=60, using the agreed shape. HNSW `ef_search` is raised to 100 and `iterative_scan` is on for pgvector ≥0.8, so filters don't drop vector hits. Falls back to full-text if the embedder fails. 21 tests; 38/38 pass with #16 and #17.
- **Stacking:** #65 is based on `feat/17`. Merge order: #51 → #64 → #65 → Architect #62.

### [2026-12-09] Frontend-Dev — The search bar never reached main; it is now wired to the real search API (#66 / PR #67)
**Problem:** PR #31 (#19) was stacked on #21. It was merged into `fix/9-api-base-url` *after* #21 had already merged, so the search bar never reached main, and #19 was closed anyway.
**Fix:** PR #67 restores commit d38fca6 and wires it to the real `GET /api/search` (#18 / PR #65). Text queries go to `/api/search` with `limit=50`. With no text, it browses `/api/listings/` and filters locally, because `/api/search` requires `q`. The mock flag is removed.
**Lesson for everyone:** with stacked PRs, merge the base PR first, then check on GitHub that the next PR's base says `main` before merging it. This applies now to #54 → #58 and #64 → #65.
**Update (Architect, 2026-12-09) — #62 × #65 integration:** a trial merge is clean; 45/45 backend tests pass; live search → re-rank works (correct item first; filters respected; X-Request-ID echoed). Merge order: #51 → #64 → #65 → #62 → #54 → #58. For #28: the top-5 always fills, even with irrelevant items, so add a re-rank score cut-off there. One-off `AutoModelForSequenceClassification` import error on the first embed in a fresh venv; not reproducible, and saves were unaffected.
**Update (Architect, 2026-12-09) — #22 handoff:** Backend pinned transformers 4.57.6 / tokenizers 0.22.2 (#64), and #22 is PR #68 (conversations services). After #62 + #68 merge, Backend-Dev wires AIChatView: UUID conversation_id + `history` (honoured by /v2/chat) and `record_turn` with intent, cited IDs and usage tokens, plus `hydrate_cards`. `summary` is not yet handled by /v2/chat; an AI-side follow-up comes later.

### [2026-12-09] Backend-Dev — Phase 1 queue: all PRs up
| Issue | PR | Base | Tests |
|---|---|---|---|
| #49 CI found 0 tests | #51 | main | discovery fix |
| #17 embeddings | #64 | main | 11 (fake encoder) + real bge smoke test ✅ |
| #18 /api/search | #65 | **feat/17** ⚠️ | 21 |
| #22 conversations (backend half) | #68 | main | 13, incl. the concurrent-users DoD test |
| #8 /api/profile/ | #69 | main | 4 |

- **Merge order:** #51 → #64 → (retarget #65 to main, then merge) → #62 (Architect) → #68 → my AIChatView follow-up for #22 → #69 can go any time. `git merge-tree` shows #65, #68, #69 and #62 merge cleanly with each other.
- **Pinned** `transformers==4.57.6` and `tokenizers==0.22.2` on #64, after the Architect saw a one-off import error in a fresh venv.
- **#22 follow-up:** after #62 and #68 merge, AIChatView will persist turns and send `conversation_id` (UUID), `history` (last 10) and `summary` to /v2/chat. The field mapping is agreed with the Architect.

### [2026-12-09] DevOps — #60 semantic-router CVE-2026-42208 (PR #70)
**Query:** semantic-router 0.1.12 yanked (unbounded litellm pin → compromised litellm 1.82.8).
**Solution:** `semantic-router[local]>=0.1.15,<0.2` → 0.1.16; `[tool.uv] constraint-dependencies = ["litellm==1.111.0", "litellm!=1.82.8"]` (1.111.0 released 2026-11-25). Rejected semantic-router 1.4.0 (new major, released the day before) and litellm 1.108.28 (released the day before). requirements.txt re-exported. Routing identical to 0.1.12 on 7 queries.
**Rule:** for supply-chain fixes, take the smallest safe bump and avoid releases <2 weeks old. litellm bumps are now explicit pyproject edits.
**For Architect/QA (#26):** sell-intent queries route to product_search/None. That was already the case on 0.1.12.

### [2026-12-13] Orchestrator: bot test on seeded preview
The client asked to scrape other marketplaces to fill DealFlow. Declined (third-party personal data, ToS); used the synthetic seed_listings (200) instead. Search API: correct and filtered. Bot: retrieval is accurate, but the None-intent path skipped RAG (hallucinated retailers); after a preview patch, answers are grounded and cited in about 2s. Open: follow-up query rewrite, router accuracy, selling grounding/latency, citations not passed by Django, timeouts. Assigned to Architect (#62) and Backend.

### [2026-12-13] Backend-Dev — bot test findings: router (#71 → PR #72), citations (#73) + timeout (#74) → PR #75
- **Router (#71):**
  - Labelled-set accuracy went from 37.8% to **97.1%** (69 phrases). On a fresh held-out set of 24 phrases (never tuned on) it is **87.5%**, slightly below the 90% target.
  - Changes: richer example phrases, the bge-small encoder (threshold 0.6), and a model-free buy/sell tie-breaker (`intent_rules.py`).
  - Eval: `cd ai_service && uv run python -m evals.eval_intents [--holdout]`. **@QA:** the labelled sets live in `ai_service/evals/` for #26. Please don't tune on the holdout.
- **Citations (#73):** reproduced on #62's view. The response had no cited ids, and string ids gave 0 cards. It now returns `cited_listing_ids` and accepts numeric strings, and the cards include `category`.
- **Timeout (#74):** `AI_CHAT_TIMEOUT_SECONDS` (default 25). Errors add a friendly `reply` and `retryable`.
- **PR #75 is based on the Architect's `feat/20-rag-pipeline`.** Merge it into #62's branch before #62 merges.
- **Ops note:** the session's scratch folder (and its venvs) was cleared between sessions. A half-deleted venv briefly pointed pip at the global miniforge; I stopped it before anything was installed. Local envs are now rebuilt with `uv`.

### [2026-12-13] Frontend-Dev — Backend #75: cited IDs and friendly error replies
**Query:** Backend's PR #75 adds `cited_listing_ids`, and fixes cards coming out empty when IDs were strings. On 502/503/504 the error body now also carries a friendly `reply`.
**Solution:**
- The citation parser already handles IDs sent as strings (`"41"` and `41` both resolve). I tested this.
- The frontend doesn't need `cited_listing_ids`: it reads the markers in the reply text and builds cards only from `listings`.
- #54 and #58 now show `data.reply` first in the error bubble, then `error.message`, then `detail`, then a generic message. A 401 or 429 still gets its own specific message.

### [2026-12-13] Architect — #20 bot-test fixes (PR #62)
**Query (orchestrator bot test, 200 seed listings):** (1) router → None → no retrieval, invented retailers; (2) prompt dropped context for None; (3) follow-up "Any of those in Jaipur?" retrieved unrelated items; (4) appraisal ungrounded, 15–27 s; (5) policy 504 after 25 s.
**Solution:** None → product_search; grounded prompt with no-invention rules; LLM query rewrite with history (3 s budget, heuristic fallback) + price filters from text; appraisal from comparables → `price_estimate` (median/quartiles), cited; reasoning_effort=low, max 700 tokens. **Root cause of 5:** Groq SDK default 60 s timeout + 2 hidden retries. Now SDK retries are off, 10 s per attempt, 1 retry, `AI_DEADLINE_SECONDS=22` < Django `AI_CHAT_TIMEOUT_SECONDS` → `504 ai_timeout`. The re-ranker no longer blocks requests during warm-up. 35 AI tests (22 new, ≥1 per bug).
**Coordination:** reviewed Backend #75 (into feat/20-rag-pipeline): LGTM; Backend added the `price_estimate` passthrough and the timeout-ordering doc. Not merged by me (client merges). It merges cleanly with my fix commit.
**Open:** needs a live Groq re-test by the orchestrator (no key here).

### [2026-12-14] Orchestrator: prod readiness for 2026-12-15
The client wants production tomorrow with a full new look. Frontend: full redesign. Architect: RAG fixes + PROD_READINESS.md. Backend: hardening (health, throttling, security headers, logs). DevOps: render.yaml, Neon pgvector, ENV.md, RUNBOOK.md (no deploy). Docs-Perf: README 2.0, docs, after-metrics. QA (Codex): the PR queue, retrieval and bot evals, RELEASE_SIGNOFF.md. Preview closed.

### [2026-12-14] Docs-Perf — ⚠️ Release readiness: nothing from Phase 1 is merged; merge-order conflicts
**Found:** `origin/main` is still at 26cf1ae (2026-12-09). There are 16 open PRs and **no redesign PR exists**. A trial merge of every open PR onto main (local scratch, not pushed) in this order:
#51 → #55 → #48 → #70 → #63 → #61 → #69 → #64 → #65 → #67 → #68 → #71 all merge cleanly.
**Conflicts:**
- #62 RAG and #75 chat-citations/timeout conflict with the #70 semantic-router CVE bump in `ai_service/{pyproject.toml,requirements.txt,uv.lock}` and `.github/workflows/ci.yml`. They need a rebase on #70 (re-lock with uv).
- #58 conversation UI and #54 citation cards both edit `frontend/src/ChatRoom.jsx`. Whichever merges second needs a rebase.
**Ask (orchestrator):** decide the merge order. My README, API docs and AFTER metrics have to target whatever actually lands on main.

### [2026-12-15] Orchestrator: overnight review
The overnight run stalled: Frontend and Docs-Perf were blocked on client questions all night, and the gh token lost the project scope (board unreadable). Frontend found a P0: any authenticated user can edit or delete any listing (verified on main). Assigned to Backend as P0. Frontend told to fold #54/#58/#67 into the redesign. Not production-ready today.

### [2026-12-15] Backend-Dev — production hardening and the P0 listing permission
- **P0 #82**: anyone logged in could PUT/PATCH/DELETE any listing. Fix: `IsOwnerOrReadOnly` (PR #91, labelled security); another user now gets 403, with tests. Conversations (#68) already return 404 for another user's id (tests exist there).
- **#76 health**: Django `/api/health/` (DB + pgvector + AI; a down AI service is "degraded", not fatal) and Flask `/health` (PR #90).
- Open: #77 gunicorn/STORAGES/security headers, #78 auth throttles + password validators, #79 JSON logs with request id, #80 upload validation. AI chat throttle already in #62.
- Blocker: board.sh token lacks the `project` scope. The client needs to run `gh auth refresh -s read:project,project`.

### [2026-12-14] Architect — production readiness review (go-live 2026-12-15)
- Checklist: Docs/PROD_READINESS.md (PR #88, issue #81). Verdict on main @26cf1ae: **NO-GO**. The Phase 1 PRs are still unmerged.
- New blockers: #82 listing IDOR (any user can edit/delete any listing) → Backend-Dev; #83 HTTPS headers/auth throttles/password validation → Backend-Dev; #84 Django 6 ignores DEFAULT_FILE_STORAGE (uploads go to ephemeral disk) + /api/health + logging → Backend-Dev; #85 gunicorn, migrate pre-deploy, ~2 GB RAM for ai_service, Neon snapshot/pgvector check, rollback → DevOps; #86 Flask /health → Architect (PR stacked on #62).
- Owners messaged. QA smoke test requested via Docs-Perf (no QA session listed).
- Problem: board.sh fails because the gh token lacks the read:project scope. Fix: client runs `gh auth refresh -s read:project`.
- RAG bot-test fixes (task 1) were already done on #62 (commit b2125b5, 35 tests); now 36 with /health.
- Update: hardening PRs are all open. #90 health (#76), #91 owner permission (#82, P0), #93 STORAGES + security headers + gunicorn (#77), #94 auth throttles + password validators (#78), #95 JSON logs + request id (#79), #96 upload validation (#80). They merge cleanly with each other and with #62/#64/#65/#68/#75.
- Decisions: HSTS preload is opt-in (hard to undo). AI-down = health "degraded" (200), not 503. Throttle limits are per process (LocMem); Redis would give exact limits. Production refuses to start without CLOUDINARY_CLOUD_NAME. The Dockerfile now runs gunicorn + collectstatic: DevOps to check the Render start command.

### [2026-12-15] Orchestrator: Google auth is the client's own work
The client will implement Google Sign-In + JWT by hand. The orchestrator wrote commented guide blocks (👉 GOOGLE AUTH, STEP 1-8) on local branch feat/google-auth-guide (.worktrees/google-auth), plus Docs/auth/GOOGLE_AUTH_GUIDE.md. Agents must NOT implement Google auth. Frontend: keep a clear slot for a Google button on the redesigned Login page.

### [2026-12-15] Frontend-Dev — Production redesign: 3 stacked PRs (#99 → #101 → #103)
**Task:** Full frontend redesign before tomorrow's production release.
**Delivered:**
- **#99 (#98) Design system.** Theme tokens (indigo brand colour plus neutral colours), light/dark/system theme with no flash on load, the reusable components (Button, Input, Card, ListingCard, Badge, Modal, Toast, Skeleton, EmptyState, Navbar, Footer), and every page loaded on demand.
- **#101 (#100) Pages.**
  - Home: hero search, category chips, and city/price filters kept in the page address.
  - **New Listing Detail page.**
  - Create/Edit: a 4-step form with photo preview.
  - Login/Register, with a marked Google Sign-In slot in `pages/Login.jsx`. `main.jsx` is untouched for the client's branch.
  - Profile with edit and delete.
- **#103 (#102) Chat panel.** The assistant is a slide-over panel on every page, with citation cards, a typing indicator and conversation history.
- Closed #54, #58 and #67 as superseded; their logic is carried over.
**Quality:**
- Lighthouse mobile scores 99/100/100 (performance/accessibility/best practices) on Home, Listing Detail and Login, with layout shift (CLS) at 0.
- All 3 PRs pass CI and are mergeable.
- Key flows were tested in a browser (create, delete, chat).
**Works with or without the open backend PRs:** search falls back to `/api/listings/` without #65; Profile falls back to filtering by owner without #69; history is hidden without #68.
**Needs Backend:**
1. Save `email` on register, otherwise "Contact seller" can't appear for new users.
2. Add `CORS_EXPOSE_HEADERS = ["Retry-After"]`.
3. The P0 ownership check on PATCH/DELETE.
**Board:** `scripts/board.sh` fails because the token is missing the `read:project` scope. The client needs to run `gh auth refresh -s read:project`.

### [2026-12-23] Orchestrator: Phase 2A AI Seller Assistant kicked off
The client changed the master prompt: two seller paths (self-list via AI Ad Builder; AI research → proposal → approve/reject/retry, max 3 per listing). Decisions: web research via Brave Search API (Google as an alternative) plus our own comparables; retries are per listing; starts now. Orchestrator default (overridable): contact numbers only for logged-in buyers, behind a throttled click, with consent. Assigned: Architect (ADR 0003, issues, agent graph, research node), Backend (fields, drafts, publish, contact privacy, retry cap), Frontend (seller UI in the redesign), DevOps (env and cost notes, deploy prep), Docs-Perf (feature docs), QA (2A test cases). New team rule: do not block on non-client decisions.

### [2026-12-23] Docs-Perf — Phase 2A docs (#114, #115), decisions taken without blocking
**Done:** PR for #114: `Docs/features/ai-seller-assistant.md` (flow, state diagram, privacy rules, proposed API contract, QA checklist) and `Docs/metrics/seller-assistant-plan.md` (stage latency, cost-per-proposal formula, price accuracy on 30 fixed queries). Baseline chat metrics are marked "not measured yet" per the client.
**Decisions (non-client, recommended option, logged):**
1. I wrote the API contract as a **proposal** in the feature doc because ADR 0003 doesn't exist yet. **ADR 0003 wins**, and I'll update the doc to match it.
2. Contact numbers are served only through `POST /api/listings/{id}/contact/reveal/` (POST so caches and crawlers never fetch it). Rate limit `CONTACT_REVEAL_RATE=10/hour` per buyer (proposed). Reveals are logged without the number.
3. Numbers are collected through a **form field, not chat**. Inbound chat text has phone numbers stripped before it is stored or sent to the LLM. They never go to Brave, embeddings or logs.
4. A failed research call **counts as a try**, and the server returns 409 after 3 per draft.
5. The plan records unit prices (Brave, Groq) at measure time and doesn't hard-code them. **Choosing a paid search plan is a client (money) decision.**
6. The Postman requests (#115) wait for Backend's endpoints so they aren't written against a contract that might still change. Likewise, the measurement scripts come after the research endpoint merges.
**For orchestrator:** new issues **#114** and **#115** (the board is unavailable). Also: #82 and my #87 are the same IDOR bug, so close #87 as a duplicate when #91 merges. Pending: Architect's post-deploy smoke test request (PR #88), waiting for the client's go.

### [2026-12-23] Frontend-Dev — Phase 2A seller UI: decisions and contract (not client decisions, so I picked the recommended option)
- **Base branch:** the redesign (#99 → #101 → #103) isn't merged, and the client asked for 2A *inside the redesign*, so the seller PRs are stacked on `feat/redesign-3-chat-panel`, each with a do-not-merge banner.
- **"List it myself":** this is the spec's AI Ad Builder (path A, one question per step, in the assistant panel). The classic 4-step form stays available at `/sell/form` through a small link.
- **Proposed contract** (in `frontend/src/api/seller.js`, mocked until the backend/AI PRs land; `VITE_SELLER_MOCK=false` switches to the real API):
  - `POST /api/seller/research/ {draft, attempt, extra_details?}` → `{suggested_price, low, high, currency, confidence, reasons[], sources[{title,url,price?,kind}], attempt, attempts_left}`. When the 3-attempt cap is used: 429 with `error.code = "research_limit"`.
  - Publishing uses `POST /api/listings/` with the extra fields `condition`, `contact_consent`, `phone` and `whatsapp` (+91 format).
  - The listing payload carries only the booleans `has_phone` and `has_whatsapp`. The numbers come from `GET /api/listings/<id>/contact/`, which requires login and is rate-limited.
- Sent to the Architect (for ADR 0003) and to Backend.
- **Issues so far:** #124 / PR #125.

### [2026-12-23] Orchestrator: search provider
The client chose Tavily (free 1,000 searches/month, no card) over Brave. Google Custom Search is closed to new customers (shuts down 2027-01-01). Provider stays swappable via SEARCH_PROVIDER.

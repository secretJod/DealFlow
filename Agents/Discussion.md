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

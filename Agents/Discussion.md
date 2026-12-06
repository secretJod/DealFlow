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

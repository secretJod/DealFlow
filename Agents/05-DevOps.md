# Agent: DevOps
**Role:** CI/CD, environments, the only agent allowed to deploy to production
**Rules:** work on a feature branch, open a PR linked to an issue, log questions and solutions in `Discussion.md`, never merge without client approval.

## Prompt history
### Session 1 — 2026-12-06
Onboard to the existing DealFlow codebase (backend / ai_service / frontend). Audit your area, record findings in Discussion.md, and help build the kanban of features that already exist.

### Session 1 (cont.): 2026-12-06
Task: GitHub issue #7. Harden backend/src/core/settings.py for production: DEBUG defaults to False, ALLOWED_HOSTS and CORS origins come from env vars (keep localhost for dev), fail loudly when DJANGO_SECRET_KEY is missing in prod, and update the env docs. Also set debug=False on the Flask app by default (env flag). Branch fix/7-harden-settings from origin/main and follow the same board/PR/QA/Discussion/TASK COMPLETE flow. Do not deploy.

### Session 1 — 2026-12-06 (task 2)
Issue #7: harden backend settings.py for prod (DEBUG default False, ALLOWED_HOSTS/CORS from env with localhost for dev, fail loudly without DJANGO_SECRET_KEY in prod, env docs), Flask debug=False by default via env flag. Branch fix/7-harden-settings, full board/PR/QA flow, no deploy.

### 2026-12-06
Protocol update: re-read /Users/karanupadhyay/WorkSpace/DealFlow/Agents/PROTOCOL.md now. The client is part of the team and is watching your pane. From now on, explain your work in plain language: print a '🔧 WORKING ON' line when you start, a '→' line at each step, '❓ QUESTION FOR CLIENT' when you need a decision, and the TASK COMPLETE block when you finish.

### Session 1 — 2026-12-06 (protocol update)
Re-read Agents/PROTOCOL.md. Talk to the client in plain language: 🔧 WORKING ON at start, → per step, ❓ QUESTION FOR CLIENT when blocked, TASK COMPLETE block at end.

### 2026-12-06: DealFlow 2.0 kickoff
Client approved the DealFlow 2.0 roadmap. It's in PR #15, branch docs/roadmap-v2: read Docs/ROADMAP.md there with 'git show origin/docs/roadmap-v2:Docs/ROADMAP.md'. Always branch from origin/main, one issue per PR, keep PRs small, and narrate in your pane. Task: Phase 0, issue #10 (CI side). Add docker-compose.yml with Postgres plus pgvector (image pgvector/pgvector:pg16), backend, ai_service and frontend for local dev, and a GitHub Actions workflow that runs backend tests and the frontend build/lint on each PR. Do not deploy anything.

### Session 1 — 2026-12-06 (task 3)
Phase 0 issue #10 (CI side): docker-compose.yml with pgvector/pgvector:pg16, backend, ai_service, frontend; GitHub Actions running backend tests + frontend build/lint on each PR. Branch from origin/main, small PR, narrate, no deploy.

### 2026-12-09
Bug: ai_service/requirements.txt missing semantic-router[local], torch, transformers, langchain-huggingface → ModuleNotFoundError. Generate from uv.lock or install from pyproject in Dockerfile. Docker Desktop cannot reach PyPI → README note/fallback. Open issue, fix on branch, follow protocol.

### 2026-12-09: Phase 1
Client instruction: complete Phase 1 of Docs/ROADMAP.md (now on main). All earlier PRs are merged, so branch from a fresh origin/main. Small PRs, one issue each, narrate in your pane. Your task: make sure CI runs backend tests against a pgvector Postgres service (pgvector/pgvector:pg16) so the embedding and search tests run in CI; cache the HuggingFace models in CI; and add a 'make dev' or scripts/dev.sh that starts the stack natively (DB in Docker, apps on the host), since Docker can't reach PyPI on the client's Mac. No deploys.

### 2026-12-09 (Phase 1)
Complete Phase 1 DevOps: CI runs backend tests against pgvector service (pgvector/pgvector:pg16) so embedding/search tests run; cache HF models in CI; add make dev / scripts/dev.sh (DB in Docker, apps on host). Fresh origin/main, small PRs, narrate, no deploys.

### 2026-12-09
Priority security task: issue #60. semantic-router 0.1.12 was yanked (CVE-2026-42208, compromised litellm wheel). Upgrade ai_service to a safe semantic-router (>=0.1.15) via uv, regenerate requirements.txt from uv.lock, check that no affected litellm version is pinned in uv.lock, run the AI service and confirm intent routing still works. Open a PR and follow the protocol.

### 2026-12-09 (security)
Issue #60: upgrade semantic-router >=0.1.15 (0.1.12 yanked, CVE-2026-42208 compromised litellm), regenerate requirements.txt from uv.lock, verify no affected litellm pinned, run AI service and confirm intent routing. PR + protocol.

### 2026-12-14: Prod readiness
CLIENT DEADLINE: DealFlow goes to production TOMORROW (2026-12-15). Tonight, make it production-ready with a completely new look. Branch from fresh origin/main, small PRs, narrate in your pane, and everything goes through QA and then client approval. Nobody deploys except DevOps, and only after the client says go. Your task: prepare (do NOT run) the production deploy for tomorrow. (1) render.yaml blueprint: backend web service (gunicorn, runs migrate on release), AI service (warm-up on boot, enough memory for torch and the models; consider CPU-only torch wheels to shrink the image), and the frontend as a static site with SPA rewrites and VITE_API_URL. (2) Neon: CREATE EXTENSION vector, connection pooling URL, and a plan for the embed_listings backfill. (3) A complete env var matrix in Docs/deploy/ENV.md (names only, never values). (4) Docs/deploy/RUNBOOK.md: step-by-step deploy, smoke tests, rollback, and who does what. (5) CI must be green on main. Then print ❓ QUESTION FOR CLIENT listing exactly which secrets and accounts you need from the client tomorrow (Render, Neon, Groq, Cloudinary).

### 2026-12-23: Phase 2A AI Seller Assistant
NEW CLIENT DIRECTION (2026-12-23): AI Seller Assistant, Phase 2A, starting now. Read the section '## Change: AI Seller Assistant' in ~/WorkSpace/DealFlow/MASTER_PROMPT.md first. Rules still apply: branch from fresh origin/main, one issue per PR, narrate in your pane, QA tests, the client approves and merges, only DevOps deploys. If a question isn't the client's decision to make, pick the recommended option, log it in Discussion.md and keep going instead of blocking. Ask the client only about money, secrets or product direction. Note: the board can't be read or updated right now (token missing the project scope), so create issues with labels and tell the orchestrator their numbers. Add SEARCH_PROVIDER, BRAVE_API_KEY and GOOGLE_SEARCH_* to Docs/deploy/ENV.md and render.yaml (names only), and add a monthly cost and rate-limit note for the search API to the runbook. Then continue the deploy prep from before (render.yaml, Neon pgvector, RUNBOOK.md) and get CI green. No deploys.

### 2026-12-23
CLIENT DECISION (2026-12-23): the research node uses the TAVILY Search API, not Brave. Reasons: 1,000 free searches/month, no credit card, and it returns cleaned page content suited to an LLM. Implement a TavilyProvider behind the SearchProvider interface (SEARCH_PROVIDER=tavily, TAVILY_API_KEY; basic search depth = 1 credit, use advanced only if needed). Keep Exa/Serper/Brave as possible future providers (interface only, no code needed now). Same guardrails: comparables first, 24h cache, at most 2-3 Tavily calls per research attempt, SEARCH_MONTHLY_LIMIT default 900 with comparables-only fallback. No Brave attribution needed. Update ADR 0003 and the issues accordingly.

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

### 2026-12-23: Deploy to prod-mac
CLIENT ORDER: deploy DealFlow to the client's own production server "prod-mac" NOW, following the client's platform docs. This REPLACES the Render/Neon plan (drop render.yaml). The client's rules, summarised from ~/WorkSpace/prod_cred (read ADDING-AN-APP.md, PORTS.md, PROD-SETTINGS.md and docs/07-strict-pipeline.md there; NEVER open secrets.env, ACCESS.md, ACCESS.vars, zrok.env or *.pem, and NEVER edit anything for the other apps links/aqspace):
• Slot 3: the web entry is 127.0.0.1:8300 (only that port, loopback only, nothing else published). Admin 8301-8309 is unused. The public URL is https://dealflow.shares.zrok.io (zrok reserved name "dealflow").
• Repo needs: docker-compose.yml + deploy/docker-compose.prod.yml. Build a stack with an nginx (or Caddy) gateway on 8300 that serves the built React frontend and proxies /api to Django (gunicorn); ai_service, Postgres (pgvector/pgvector:pg16) and the HF model cache are internal-only (no host ports). State goes ONLY in /Users/deploy/prod/data/dealflow via a ${DF_DATA_DIR} variable or named volumes. restart: unless-stopped, mem_limit on every service (torch + models are big; use CPU-only torch wheels; keep the total modest), log rotation, no privileged, no host network, no docker socket, mounted config :ro. Health: GET /api/health/ returns 200 (Backend PR #90 has it; cherry-pick it if needed so main has it).
• Django must accept Host dealflow.shares.zrok.io (ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS, CORS) via env. The frontend is built with VITE_API_URL="" (same origin through the gateway).
• Startup: migrate, then a one-off embed_listings; warm up the AI models before health turns green.
• .github/workflows/deploy.yml: copy secretJod/AqSpace's deploy.yml (read it with scripts/gh.sh api repos/secretJod/AqSpace/contents/.github/workflows/deploy.yml), then change runs-on to [self-hosted, prod-dealflow], the guard to RUNNER_NAME=prod-mac-dealflow and workspace /Users/deploy/prod/runners/dealflow/_work/*, the env step writes $PROD_ROOT/apps/dealflow/shared/*.env, and the release step runs deploy-app.sh deploy dealflow. Keep the triggers exactly (workflow_run of CI on main + workflow_dispatch, never pull_request). CI must be named "CI" and be green.
• Settings: deploy/env.production.example ([secrets]: DJANGO_SECRET_KEY, POSTGRES_PASSWORD, GROQ_API_KEY, TAVILY_API_KEY, INTERNAL_API_TOKEN, CLOUDINARY_* ; [variables]: GROQ_MODEL, ALLOWED_HOSTS, PUBLIC_ORIGIN=https://dealflow.shares.zrok.io, SEARCH_PROVIDER=tavily) and scripts/push-prod-env.sh copied from AqSpace. Confirm with git check-ignore that deploy/.env.production is ignored. Never fill in or print values.
• Write Docs/deploy/PROD-MAC.md: the exact list of steps the CLIENT must run on prod-mac (APP_DEALFLOW_* lines for ~/prod/config/prod.env, the dealflow blocks for runtime/deploy-app.sh, prodctl and setup.sh loops, modelled on aqspace = build on the Mac; zrok create name dealflow; setup.sh files; setup.sh github runners services; fill deploy/.env.production and run push-prod-env.sh). Also prepare the PORTS.md slot-3 row text for the client to paste.
Open one PR "deploy: DealFlow on prod-mac (slot 3, dealflow.shares.zrok.io)", narrate, and print ❓ QUESTION FOR CLIENT when you need the client to run the prod-mac steps. The first deploy happens automatically when the client merges to main, which needs the client's approval.

### 2026-12-14 / 12-23
Prod deploy prep (no deploy): render.yaml (backend gunicorn+migrate, AI warm-up/2GB/CPU torch, static frontend SPA+VITE_API_URL), Neon pgvector + pooled URL + embed_listings plan, Docs/deploy/ENV.md (names only), RUNBOOK.md, CI green, client question on secrets/accounts. 12-23: Phase 2A — search env names + search cost/rate-limit note; client switched Brave → Tavily.

### 2026-12-23/24 — Client order: deploy on prod-mac
Deploy DealFlow to the client's prod-mac per the platform docs (slot 3, 127.0.0.1:8300 only, https://dealflow.shares.zrok.io). Gateway + gunicorn + internal ai/pgvector; state in /Users/deploy/prod/data/dealflow; limits/log rotation/no privileged; migrate + embed_listings + AI warm-up before health; deploy.yml copied from AqSpace (runner prod-mac-dealflow); env template + push-prod-env.sh; Docs/deploy/PROD-MAC.md with client steps + PORTS.md row; one PR; replaces Render/Neon.
Orchestrator follow-up: the zrok name `dealflow` is reserved; read-only SSH over the LAN; keep total mem_limit ≤ ~2.5 GiB.

### 2026-12-24
Orchestrator: AQspace's team sent the real prod-mac guide; read ~/WorkSpace/DealFlow/Docs/deploy/AQSPACE-PROD-MAC-GUIDE.md now and follow it. KEY CORRECTIONS to my earlier brief: (1) zrok is NOT live on prod-mac. Serving is the Cloudflare Worker → cloudflared quick tunnel → 127.0.0.1:8300, so the public URL is https://dealflow.karanupadhyay1220.workers.dev. Set ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS and PUBLIC_ORIGIN to that (keep dealflow.shares.zrok.io as a second allowed host for later), and use APP_DEALFLOW_HOST_HEADER if needed. (2) MEMORY is the blocker: the VM has almost no headroom, so give the client a precise per-service memory table and the minimum total. Consider moving the heavy AI models out of Docker (e.g. a hosted embedding/rerank API) or a smaller stack so the total is as small as possible. (3) In PROD-MAC.md, list the exact diff blocks for deploy-app.sh, prodctl and setup.sh modelled on aqspace, ready for the client to paste, plus metrics port 20243. Close or replace the Render PR #134.

### 2026-12-24
Orchestrator, CLIENT REQUIREMENT: production BUILDS only, minimum RAM and disk. Measured on prod-mac just now: real usage is aq-api 71 MiB and notes-ai 46 MiB; links isn't running; about 4.4 GiB is free in the VM. AQspace's figures were limits, not usage, so DealFlow fits and needs no VM changes. Build it as: (1) frontend: multi-stage Dockerfile, npm ci && npm run build, then copy dist into nginx:alpine, which is also the gateway on 8300 (serves static files, proxies /api to Django); no Node at runtime. (2) backend: python:3.12-slim multi-stage, gunicorn with 2 workers, no dev deps, collectstatic at build time. (3) ai_service: gunicorn with 1-2 workers, and swap torch/sentence-transformers for ONNX via fastembed (bge-small-en-v1.5 embeddings and the ms-marco-MiniLM cross-encoder reranker both exist there). If the semantic-router encoder forces torch, use its fastembed encoder. Bake the models into the image at build time (no download on boot). (4) postgres pgvector:pg16 with small shared_buffers. mem_limits: gateway 64m, backend 384m, ai 768m, db 384m (about 1.6 GiB ceiling, about 0.8 GiB expected). Keep images small (target under 700 MB for ai) and report the measured image sizes and idle RAM in the PR. Coordinate the ONNX switch with the Architect and Backend (the embedding code in #64 and the reranker in #62).
- Orchestrator 2026-12-24: real guide (workers.dev not zrok, HOST_HEADER, metrics 20243, paste-ready diffs); CLIENT: production builds only, min RAM/disk, ONNX fastembed, baked models, limits 64/384/768/384, report sizes + idle RAM.

### 2026-12-24 — Team rule (client instruction via orchestrator)
Never replace a technology or decision the client chose (LangGraph, Tavily, Codex for QA, production builds). If you disagree, print a QUESTION FOR CLIENT with your reasons and wait.

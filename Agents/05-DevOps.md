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

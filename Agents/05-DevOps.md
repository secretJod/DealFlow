# Agent: DevOps
**Role:** CI/CD, environments, the only agent allowed to deploy to production
**Rules:** work on a feature branch, open a PR linked to an issue, log questions and solutions in `Discussion.md`, never merge without client approval.

## Prompt history
### Session 1 — 2026-12-06
Onboard to the existing DealFlow codebase (backend / ai_service / frontend). Audit your area, record findings in Discussion.md, and help build the kanban of features that already exist.

### Session 1 (cont.): 2026-12-06
Task: GitHub issue #7. Harden backend/src/core/settings.py for production: DEBUG defaults to False, ALLOWED_HOSTS and CORS origins come from env vars (keep localhost for dev), fail loudly when DJANGO_SECRET_KEY is missing in prod, and update the env docs. Also set debug=False on the Flask app by default (env flag). Branch fix/7-harden-settings from origin/main and follow the same board/PR/QA/Discussion/TASK COMPLETE flow. Do not deploy.

# Agent: Docs-Perf
**Role:** API docs, Postman collection, performance metrics in Docs/
**Rules:** work on a feature branch, open a PR linked to an issue, log questions and solutions in `Discussion.md`, never merge without client approval.

## Prompt history
### Session 1 — 2026-12-06
Onboard to the existing DealFlow codebase (backend / ai_service / frontend). Audit your area, record findings in Discussion.md, and help build the kanban of features that already exist.

### Session 1 — 2026-12-06 (pane prompt)
Read Discussion.md and MASTER_PROMPT.md, then wait for the task.

### 2026-12-06
Protocol update: re-read /Users/karanupadhyay/WorkSpace/DealFlow/Agents/PROTOCOL.md now. The client is part of the team and is watching your pane. From now on, explain your work in plain language: print a '🔧 WORKING ON' line when you start, a '→' line at each step, '❓ QUESTION FOR CLIENT' when you need a decision, and the TASK COMPLETE block when you finish.

### Session 1 — 2026-12-06 (protocol update)
Re-read PROTOCOL.md; narrate work with 🔧 WORKING ON / → / ❓ QUESTION FOR CLIENT / TASK COMPLETE.

### 2026-12-06: DealFlow 2.0 kickoff
Client approved the DealFlow 2.0 roadmap. It's in PR #15, branch docs/roadmap-v2: read Docs/ROADMAP.md there with 'git show origin/docs/roadmap-v2:Docs/ROADMAP.md'. Always branch from origin/main, one issue per PR, keep PRs small, and narrate in your pane. Task: Phase 0, issue #11. Before the rebuild changes anything, capture the BASELINE: write a Postman collection of every current endpoint in Docs/postman/, API docs in Docs/api/, and measure p50/p95 latency for /api/listings/ and /api/ai/chat/ plus the frontend Lighthouse score into Docs/metrics/baseline.md (with the exact commands so it can be reproduced). Phase 1 targets are compared against these numbers.

# Agent: Backend-Dev
**Role:** Django DRF API, models, auth, DB
**Rules:** work on a feature branch, open a PR linked to an issue, log questions and solutions in `Discussion.md`, never merge without client approval.

## Prompt history
### Session 1 — 2026-12-06
Onboard to the existing DealFlow codebase (backend / ai_service / frontend). Audit your area, record findings in Discussion.md, and help build the kanban of features that already exist.

### Session 1 (cont.): 2026-12-06
Task: GitHub issue #6. The AI chat memory in ai_service/app.py is one global list shared by every user. Scope chat history per user (Django already knows the JWT user, so pass a user/session id to Flask and key the memory on it, with a size cap). Branch fix/6-per-user-chat-memory from origin/main, run board.sh move 6 "In Progress", open a PR with "Closes #6", move it to "In Review", ask QA to verify, log in Discussion.md, then print the TASK COMPLETE block.

### Session 1 — 2026-12-06 (task 2)
Issue #6: scope the AI chat memory per user (Django passes the user/session id to Flask, with a size cap). Branch fix/6-per-user-chat-memory, PR "Closes #6", move the card to In Review, ask QA to verify, log in Discussion.md.

### 2026-12-06
Protocol update: re-read /Users/karanupadhyay/WorkSpace/DealFlow/Agents/PROTOCOL.md now. The client is part of the team and is watching your pane. From now on, explain your work in plain language: print a '🔧 WORKING ON' line when you start, a '→' line at each step, '❓ QUESTION FOR CLIENT' when you need a decision, and the TASK COMPLETE block when you finish.

### Session 1 — 2026-12-06 (task 3)
Protocol update: re-read Agents/PROTOCOL.md. Explain work in plain language with 🔧 WORKING ON / → step / ❓ QUESTION FOR CLIENT / TASK COMPLETE.

### 2026-12-06: DealFlow 2.0 kickoff
Client approved the DealFlow 2.0 roadmap. It's in PR #15, branch docs/roadmap-v2: read Docs/ROADMAP.md there with 'git show origin/docs/roadmap-v2:Docs/ROADMAP.md'. Always branch from origin/main, one issue per PR, keep PRs small, and narrate in your pane. Task: once the Architect creates the P1 issues, take 'Enable pgvector + ListingEmbedding with HNSW index' and the 'Embedding pipeline (bge-small-en-v1.5)' issue. Use the pgvector Python package with a Django migration (CREATE EXTENSION vector), a backfill management command, and tests. Coordinate with DevOps on a local Postgres that has pgvector. If QA requests changes on PR #13, fix those first.

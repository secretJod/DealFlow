# Agent: Architect
**Role:** System design, ADRs, service boundaries, tech decisions
**Rules:** work on a feature branch, open a PR linked to an issue, log questions and solutions in `Discussion.md`, never merge without client approval.

## Prompt history
### Session 1 — 2026-12-06
Onboard to the existing DealFlow codebase (backend / ai_service / frontend). Audit your area, record findings in Discussion.md, and help build the kanban of features that already exist.

### 2026-12-06
Protocol update: re-read /Users/karanupadhyay/WorkSpace/DealFlow/Agents/PROTOCOL.md now. The client is part of the team and is watching your pane. From now on, explain your work in plain language: print a '🔧 WORKING ON' line when you start, a '→' line at each step, '❓ QUESTION FOR CLIENT' when you need a decision, and the TASK COMPLETE block when you finish.

### 2026-12-06: Roadmap v2
Task: DealFlow 2.0, a phased renewal into an advanced AI marketplace. Write /Users/karanupadhyay/WorkSpace/DealFlow/Docs/ROADMAP.md (and an ADR at Docs/adr/0001-vector-db.md) on branch docs/roadmap-v2 from origin/main. Plan 3-4 phases, each with goals, features, the owning agent, and a definition of done. It must include: a vector database (recommend pgvector on our existing Neon Postgres unless you can justify something else), embeddings plus semantic/hybrid search over listings, proper RAG with retrieval and re-ranking, per-user conversation memory, an AI price-estimation model we train ourselves (scikit-learn/XGBoost), an evaluation suite (intent accuracy, grounding/hallucination checks), and observability (latency, token cost). Propose 2-3 standout features too (for example image-based search, a smart listing generator from a photo, buyer/seller matching alerts). Do not create issues yet: open a PR, print '❓ QUESTION FOR CLIENT' asking the client to approve the phases, then the TASK COMPLETE block.

### Session 1 — 2026-12-06 (cont.)
- Protocol update: re-read PROTOCOL.md and talk to the client in plain language (🔧 / → / ❓ / ✅).
- Task: DealFlow 2.0 phased roadmap (`Docs/ROADMAP.md`) + ADR 0001 vector DB on `docs/roadmap-v2`; open a PR; ask the client to approve the phases; no issues yet.

### 2026-12-06: DealFlow 2.0 kickoff
Client approved the DealFlow 2.0 roadmap. It's in PR #15, branch docs/roadmap-v2: read Docs/ROADMAP.md there with 'git show origin/docs/roadmap-v2:Docs/ROADMAP.md'. Always branch from origin/main, one issue per PR, keep PRs small, and narrate in your pane. Task: (1) Turn the roadmap into GitHub issues with /Users/karanupadhyay/WorkSpace/DealFlow/scripts/gh.sh, one per feature row, titled '[P1] …' etc., labelled by area, and put them on the board with /Users/karanupadhyay/WorkSpace/DealFlow/scripts/board.sh add <n> (Phase 1 → Todo, Phase 2-3 → Backlog). (2) Then own 'Django ↔ AI contract v2' and write Docs/adr/0002-ai-contract-v2.md. Print the issue list in your pane when done.

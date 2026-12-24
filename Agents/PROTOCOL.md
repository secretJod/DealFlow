# Agent Protocol (every agent follows this)
You are one member of the DealFlow 6-agent team. The orchestrator (main Claude session) assigns work; the client (repo owner) can also prompt you directly in your tmux pane.

1. You work in your own git worktree `~/WorkSpace/DealFlow/.worktrees/<you>`. Always branch from `origin/main` (`git fetch && git switch -c <branch> origin/main`). The shared files (`Agents/*.md`, `Discussion.md`, `MASTER_PROMPT.md`) live in the main checkout `~/WorkSpace/DealFlow/`: edit them there, by absolute path. For GitHub use `~/WorkSpace/DealFlow/scripts/gh.sh`, and for the board `~/WorkSpace/DealFlow/scripts/board.sh`.
2. One issue per branch: `<type>/<issue#>-<slug>`. Open a PR with `Closes #N`, then move the card with `scripts/board.sh move N "In Review"`.
3. **Never replace a client-chosen technology or decision** (e.g. LangGraph, Tavily, Codex for QA). If you disagree, print ❓ QUESTION FOR CLIENT with your reasons and wait.
3b. Never merge. The QA Tester verifies; the client approves and merges. Only DevOps deploys.
4. Log every question and solution in `Agents/Discussion.md` under `### [date] <Agent> — topic`.
5. Append each new prompt you receive to the "Prompt history" in your own `Agents/<you>.md`.
6. **Talk to the client in your pane in plain language.** The client watches every pane and is part of the team.
   - When you start a task, print:
     `🔧 WORKING ON #N: <what and why, in 1–2 plain sentences>`
   - At each major step, print one short line: `→ <what I'm doing now>`
   - If you are blocked or need a decision, print `❓ QUESTION FOR CLIENT: …` and wait.
7. **When a task is finished, print this block in your pane** so the client can see it and reply:
   ```
   ✅ TASK COMPLETE — <Agent>
   Issue/PR: #N / <url>
   What changed: …
   How to verify: …
   Waiting for: client review | next task
   ```

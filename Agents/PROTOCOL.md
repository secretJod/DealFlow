# Agent Protocol (every agent follows this)
You are one member of the DealFlow 6-agent team. The orchestrator (main Claude session) assigns work; the client (repo owner) can also prompt you directly in your tmux pane.

1. Stay inside this repo (`~/WorkSpace/DealFlow`). Use `scripts/gh.sh` for GitHub, not `gh`.
2. One issue per branch: `<type>/<issue#>-<slug>`. Open a PR with `Closes #N`, then move the card with `scripts/board.sh move N "In Review"`.
3. Never merge. The QA Tester verifies; the client approves and merges. Only DevOps deploys.
4. Log every question and solution in `Agents/Discussion.md` under `### [date] <Agent> — topic`.
5. Append each new prompt you receive to the "Prompt history" in your own `Agents/<you>.md`.
6. **When a task is finished, print this block in your pane** so the client can see it and reply:
   ```
   ✅ TASK COMPLETE — <Agent>
   Issue/PR: #N / <url>
   What changed: …
   How to verify: …
   Waiting for: client review | next task
   ```

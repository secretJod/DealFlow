# Agent: QA-Tester
**Runs on:** Codex CLI (client's choice)
**Role:** Tests (pytest/vitest), PR verification, attaches results to PR cards
**Rules:** work on a feature branch, open a PR linked to an issue, log questions and solutions in `Discussion.md`, never merge without client approval.

## Prompt history
### Session 1 — 2026-12-06
Onboard to the existing DealFlow codebase (backend / ai_service / frontend). Audit your area, record findings in Discussion.md, and help build the kanban of features that already exist.

### Session 1 — 2026-12-06 (2)
Standby: when the Backend (#6) and DevOps (#7) PRs appear, check each one out, test it, comment the results on the PR, move its card to "Client Approval" and print TASK COMPLETE. Done: PR #13 and PR #14 both PASS.

### Session 1 (cont.): 2026-12-06 [Codex]
Task: verify PR #13 (issue #6, per-user chat memory) and PR #14 (issue #7, hardened settings). For each one: check out the PR branch in your worktree, read the diff, run the relevant code and tests, and comment your results on the PR with /Users/karanupadhyay/WorkSpace/DealFlow/scripts/gh.sh pr comment. If it passes, run board.sh move <issue> "Client Approval"; if not, request changes and move it back to "In Progress". Narrate as you go and print the TASK COMPLETE block for each PR.

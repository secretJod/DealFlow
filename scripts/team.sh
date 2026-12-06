#!/usr/bin/env bash
# Launch the DealFlow agent team: one tmux session, 6 panes, one interactive Claude per agent.
#   scripts/team.sh            start (or reattach)
#   scripts/team.sh kill       stop the team
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; S=dealflow-team
[ "${1:-}" = kill ] && { tmux kill-session -t $S; exit; }
if ! tmux has-session -t $S 2>/dev/null; then
  AGENTS=(01-Architect 02-Backend-Dev 03-Frontend-Dev 04-QA-Tester 05-DevOps 06-Docs-Perf)
  tmux new-session -d -s $S -c "$ROOT" -n team
  for i in 1 2 3 4 5; do tmux split-window -t $S:team -c "$ROOT"; tmux select-layout -t $S:team tiled >/dev/null; done
  tmux set -t $S pane-border-status top
  tmux set -t $S pane-border-format ' #{pane_title} '
  for i in "${!AGENTS[@]}"; do
    a=${AGENTS[$i]}; p="$S:team.$i"
    tmux select-pane -t "$p" -T "${a#*-}"
    tmux send-keys -t "$p" "claude -n '${a#*-}' --append-system-prompt \"\$(cat Agents/PROTOCOL.md Agents/$a.md)\" 'You are the ${a#*-} agent. Read Agents/Discussion.md and MASTER_PROMPT.md, then wait for your task.'" Enter
  done
fi
[ -n "${TMUX:-}" ] && tmux switch-client -t $S || tmux attach -t $S

#!/usr/bin/env bash
# Launch the DealFlow agent team: tmux session "dealflow-team", 6 panes, one interactive Claude per agent,
# each in its own git worktree (.worktrees/<agent>) so branches never collide.
#   scripts/team.sh        start (or reattach)
#   scripts/team.sh kill   stop the team
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; S=dealflow-team
[ "${1:-}" = kill ] && { tmux kill-session -t $S; exit; }
if ! tmux has-session -t $S 2>/dev/null; then
  git -C "$ROOT" fetch -q origin
  AGENTS=(01-Architect 02-Backend-Dev 03-Frontend-Dev 04-QA-Tester 05-DevOps 06-Docs-Perf)
  tmux new-session -d -s $S -c "$ROOT" -n team
  for i in 1 2 3 4 5; do tmux split-window -t $S:team -c "$ROOT"; tmux select-layout -t $S:team tiled >/dev/null; done
  tmux set -t $S pane-border-status top
  tmux set -t $S pane-border-format ' #{pane_title} '
  PANES=($(tmux list-panes -t $S:team -F '#{pane_id}'))   # pane ids work whatever your base-index is
  for i in "${!AGENTS[@]}"; do
    a=${AGENTS[$i]}; name=${a#*-}; p="${PANES[$i]}"; W="$ROOT/.worktrees/$a"
    [ -d "$W" ] || git -C "$ROOT" worktree add -q --detach "$W" origin/main
    tmux select-pane -t "$p" -T "$name"
    if [ "$a" = 04-QA-Tester ]; then   # QA runs on Codex (client's choice)
      tmux send-keys -t "$p" "cd '$W' && codex --no-daemon -s workspace-write -a on-request --add-dir '$ROOT' \"\$(cat '$ROOT/Agents/PROTOCOL.md' '$ROOT/Agents/$a.md') -- You are the QA Tester agent. Read $ROOT/Agents/Discussion.md and wait for your task.\"" Enter
      continue
    fi
    tmux send-keys -t "$p" "cd '$W' && claude -n '$name' --add-dir '$ROOT' --append-system-prompt \"\$(cat '$ROOT/Agents/PROTOCOL.md' '$ROOT/Agents/$a.md')\" 'You are the $name agent. Read $ROOT/Agents/Discussion.md and $ROOT/MASTER_PROMPT.md, then wait for your task.'" Enter
  done
fi
[ -n "${TMUX:-}" ] && tmux switch-client -t $S || tmux attach -t $S

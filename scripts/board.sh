#!/usr/bin/env bash
# DealFlow board helper (GitHub Project #3 — NOT AQspace's #2). Usage:
#   scripts/board.sh move <issue#> "<Backlog|Todo|In Progress|In Review|QA|Client Approval|Done>"
#   scripts/board.sh add <issue#> [status]
#   scripts/board.sh list
set -euo pipefail
GH="$(cd "$(dirname "$0")" && pwd)/gh.sh"
OWNER=secretJod REPO=secretJod/DealFlow NUM=3
PROJECT_ID=PVT_kwHOCJYqXM4Buzky
STATUS_FIELD=PVTSSF_lAHOCJYqXM4Buzkyzhs2SZY
option_id() {
  case "$1" in
    Backlog) echo 637ec60e ;; Todo) echo 69db6da9 ;; "In Progress") echo ce20add2 ;;
    "In Review") echo 0479b8bd ;; QA) echo 3a7fc831 ;; "Client Approval") echo 66bfb209 ;; Done) echo 3c91f418 ;;
    *) echo "unknown status: $1" >&2; exit 1 ;;
  esac
}
item_id() { "$GH" project item-list $NUM --owner $OWNER --limit 500 --format json --jq ".items[] | select(.content.number == $1) | .id"; }
set_status() { "$GH" project item-edit --id "$1" --project-id $PROJECT_ID --field-id $STATUS_FIELD --single-select-option-id "$(option_id "$2")" >/dev/null; }
case "${1:-}" in
  move)
    [ "$3" = Done ] && [ "${CLIENT_APPROVED:-}" != 1 ] && { echo "Only the client moves cards to Done (after merging)." >&2; exit 1; }
    id="$(item_id "$2")"; [ -n "$id" ] || { echo "issue #$2 is not on the board" >&2; exit 1; }
    set_status "$id" "$3"; echo "#$2 -> $3" ;;
  add)
    id="$("$GH" project item-add $NUM --owner $OWNER --url "https://github.com/$REPO/issues/$2" --format json --jq .id)"
    set_status "$id" "${3:-Backlog}"; echo "#$2 -> ${3:-Backlog}" ;;
  list)
    "$GH" project item-list $NUM --owner $OWNER --limit 500 --format json \
      --jq '.items[] | "#\(.content.number)\t\(.status // "-")\t\(.title)"' | sort -t'#' -k2 -n ;;
  *) sed -n 2,5p "$0"; exit 1 ;;
esac

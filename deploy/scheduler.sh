#!/bin/sh
# Weekly jobs for DealFlow (#137, ADR 0005). Runs in the `scheduler` service (backend image).
# - Checks hourly; runs a job only when its last success is older than its interval, so restarts
#   and redeploys never trigger extra runs (and never spend extra Tavily credits).
# - Stamps live in /state (= ${DF_DATA_DIR}/scheduler), outside the release.
# - A job whose management command doesn't exist yet is skipped (it lands with Backend's PR).
set -u
STATE=/state
INTERVAL=${MARKET_REFRESH_INTERVAL_SECONDS:-604800}   # 7 days
CREDITS=${MARKET_REFRESH_MAX_CREDITS:-300}
mkdir -p "$STATE"

due() {  # due <name> <interval-seconds>
  last=$(cat "$STATE/$1.last" 2>/dev/null || echo 0)
  [ $(( $(date +%s) - last )) -ge "$2" ]
}

while :; do
  if due market_refresh "$INTERVAL"; then
    if python manage.py help ingest_market_prices >/dev/null 2>&1; then
      echo "$(date -u +%FT%TZ) market_refresh: start (max credits $CREDITS)"
      if python manage.py ingest_market_prices --refresh --max-credits "$CREDITS"; then
        date +%s > "$STATE/market_refresh.last"
        echo "$(date -u +%FT%TZ) market_refresh: ok"
      else
        echo "$(date -u +%FT%TZ) market_refresh: FAILED (retry in 1 h)"
      fi
    else
      # No stamp: run as soon as a release ships the command. Log the skip once per container.
      [ -f /tmp/market_refresh.skipped ] || {
        echo "$(date -u +%FT%TZ) market_refresh: ingest_market_prices not available yet, skipping"
        touch /tmp/market_refresh.skipped; }
    fi
  fi
  sleep 3600
done

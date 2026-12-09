#!/usr/bin/env bash
# DealFlow native dev launcher: Postgres + pgvector runs in Docker, the three apps
# run on the host (no PyPI access needed inside Docker).
#
#   scripts/dev.sh          # start db + backend (:8000) + ai_service (:5001) + frontend (:5173)
#   scripts/dev.sh db       # start only the database
#   scripts/dev.sh down     # stop the database container (data volume is kept)
#   scripts/dev.sh check    # check prerequisites only
#
# Ctrl-C stops the three apps. The DB keeps running (stop it with `down`).
#
# Env overrides:
#   DB_PORT           host port for Postgres (default 5433; 5432 is often a local Postgres)
#   DEV_DATABASE_URL  use a different dev database. The script never reads DATABASE_URL
#                     from backend/.env, so it can't accidentally point at production (Neon).
#   SKIP_INSTALL=1    skip dependency installs (faster restarts)
#   BACKEND_PORT / AI_PORT / WEB_PORT   app ports (default 8000 / 5001 / 5173)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

export DB_PORT="${DB_PORT:-5433}"
BACKEND_PORT="${BACKEND_PORT:-8000}"; AI_PORT="${AI_PORT:-5001}"; WEB_PORT="${WEB_PORT:-5173}"
DB_URL="${DEV_DATABASE_URL:-postgres://dealflow:dealflow@localhost:${DB_PORT}/dealflow_db}"

c_blue=$'\033[34m'; c_green=$'\033[32m'; c_yellow=$'\033[33m'; c_mag=$'\033[35m'; c_red=$'\033[31m'; c_off=$'\033[0m'
say()  { printf '%s→ %s%s\n' "$c_blue" "$*" "$c_off"; }
die()  { printf '%s✖ %s%s\n' "$c_red" "$*" "$c_off" >&2; exit 1; }

check() {
  local missing=0
  for bin in docker uv npm; do
    if ! command -v "$bin" >/dev/null 2>&1; then
      printf '%s✖ missing: %s%s\n' "$c_red" "$bin" "$c_off"; missing=1
    fi
  done
  docker info >/dev/null 2>&1 || { printf '%s✖ Docker is not running (start Docker Desktop)%s\n' "$c_red" "$c_off"; missing=1; }
  [ "$missing" = 0 ] || die "install the missing tools: uv → https://docs.astral.sh/uv/ , npm → Node 20+"
  say "prerequisites OK (docker, uv, npm)"
}

ports_free() {
  local p busy=""
  for p in "$BACKEND_PORT" "$AI_PORT" "$WEB_PORT"; do
    if lsof -nP -iTCP:"$p" -sTCP:LISTEN -t >/dev/null 2>&1; then busy="$busy $p"; fi
  done
  [ -z "$busy" ] || die "port(s)$busy already in use (another DealFlow stack?). Stop it, or pick others: BACKEND_PORT=8010 AI_PORT=5011 WEB_PORT=5183 scripts/dev.sh"
}

db_up() {
  say "starting Postgres + pgvector on localhost:${DB_PORT} (docker compose service 'db')"
  docker compose up -d db >/dev/null
  local i
  for i in $(seq 1 60); do
    if docker compose exec -T db pg_isready -U dealflow -d dealflow_db -q 2>/dev/null; then
      docker compose exec -T db psql -U dealflow -d dealflow_db -qc "SET client_min_messages=warning; CREATE EXTENSION IF NOT EXISTS vector" >/dev/null
      say "database ready (pgvector enabled)"
      return 0
    fi
    sleep 1
  done
  die "database did not become ready. Is port ${DB_PORT} free? Try DB_PORT=5434 scripts/dev.sh"
}

# Prefix every line of a service's output with its coloured name.
prefix() { local name="$1" color="$2"; while IFS= read -r line; do printf '%s%-8s|%s %s\n' "$color" "$name" "$c_off" "$line"; done; }

start_backend() {
  (
    cd backend
    if [ "${SKIP_INSTALL:-}" != 1 ]; then
      [ -d .venv ] || uv venv -q
      # skip the machine-specific "-e file:///..." line some lockfile exports contain
      grep -v '^-e ' requirements.txt > .venv/dev-requirements.txt
      uv pip install -q --python .venv/bin/python -r .venv/dev-requirements.txt
    fi
    export DJANGO_DEBUG=True
    export DATABASE_URL="$DB_URL"
    export CORS_ALLOWED_ORIGINS="${CORS_ALLOWED_ORIGINS:-http://127.0.0.1:${WEB_PORT},http://localhost:${WEB_PORT}}"
    export FLASK_AI_URL="${FLASK_AI_URL:-http://127.0.0.1:${AI_PORT}/chat}"
    .venv/bin/python manage.py migrate --noinput
    exec .venv/bin/python manage.py runserver "127.0.0.1:${BACKEND_PORT}"
  ) 2>&1 | prefix backend "$c_green" &
}

start_ai() {
  (
    cd ai_service
    [ -f .env ] || printf '%s! ai_service/.env missing: copy .env.example and set GROQ_API_KEY%s\n' "$c_yellow" "$c_off"
    [ "${SKIP_INSTALL:-}" = 1 ] || uv sync -q --frozen
    export PORT="$AI_PORT"
    exec uv run --frozen --no-sync python app.py
  ) 2>&1 | prefix ai "$c_mag" &
}

start_frontend() {
  (
    cd frontend
    if [ "${SKIP_INSTALL:-}" != 1 ] && [ ! -d node_modules ]; then npm ci --no-audit --no-fund; fi
    export VITE_API_URL="${VITE_API_URL:-http://127.0.0.1:${BACKEND_PORT}}"
    exec npm run dev -- --host 127.0.0.1 --port "$WEB_PORT" --strictPort
  ) 2>&1 | prefix web "$c_yellow" &
}

up() {
  check
  ports_free
  db_up
  say "starting apps (first run installs deps; torch is large, so give it a few minutes)"
  # Stop all child processes on Ctrl-C.
  trap 'trap - INT TERM EXIT; say "stopping apps (DB keeps running: scripts/dev.sh down)"; kill 0 2>/dev/null' INT TERM EXIT
  start_ai
  start_backend
  start_frontend
  say "frontend http://127.0.0.1:${WEB_PORT} · API http://127.0.0.1:${BACKEND_PORT}/api/ · AI http://127.0.0.1:${AI_PORT} · Ctrl-C to stop"
  wait
}

case "${1:-up}" in
  up)    up ;;
  db)    check; db_up ;;
  down)  docker compose stop db && say "database stopped (data kept in the 'pgdata' volume)" ;;
  check) check ;;
  *)     die "usage: scripts/dev.sh [up|db|down|check]" ;;
esac

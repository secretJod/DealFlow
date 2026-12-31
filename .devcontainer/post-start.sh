#!/usr/bin/env bash
# Runs on every (re)start: bring the stack up (the backend runs migrations), then make sure the
# 'qa' admin test user exists. The app itself uses Google sign-in; /admin/ keeps password login.
set -euo pipefail
cd "$(dirname "$0")/.."
DC="docker compose -f docker-compose.yml -f .devcontainer/compose.codespaces.yml"
$DC up -d --wait

PW_FILE=.devcontainer/.test-password            # gitignored, stays inside this codespace
if [ -n "${DEALFLOW_TEST_PASSWORD:-}" ]; then PW="$DEALFLOW_TEST_PASSWORD"
elif [ -f "$PW_FILE" ]; then PW="$(cat "$PW_FILE")"
else PW="$(openssl rand -base64 18)"; printf '%s' "$PW" > "$PW_FILE"; chmod 600 "$PW_FILE"; fi

$DC exec -T -e QA_PW="$PW" backend python manage.py shell -c "
import os
from django.contrib.auth import get_user_model
U = get_user_model()
u, _ = U.objects.get_or_create(username='qa', defaults={'email': 'qa@example.com'})
u.is_staff = u.is_superuser = True
u.set_password(os.environ['QA_PW']); u.save()
"
APP="https://${CODESPACE_NAME:-localhost}-5173.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
echo "DealFlow is up: $APP   (admin: $APP/admin/ user 'qa', password in Codespaces secret DEALFLOW_TEST_PASSWORD or $PW_FILE)"

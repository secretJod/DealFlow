#!/usr/bin/env bash
# Runs once when the codespace is created: build the images (cached in the codespace afterwards).
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose -f docker-compose.yml -f .devcontainer/compose.codespaces.yml build

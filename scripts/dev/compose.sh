#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
COMPOSE_FILE="${ROOT_DIR}/infrastructure/compose/docker-compose.yml"

if ! command -v docker >/dev/null 2>&1; then
  echo "Error: Docker CLI is required." >&2
  exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
  echo "Error: Docker Compose plugin is required." >&2
  exit 1
fi

exec docker compose --project-directory "${ROOT_DIR}" -f "${COMPOSE_FILE}" "$@"

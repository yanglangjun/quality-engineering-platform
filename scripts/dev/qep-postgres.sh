#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
COMPOSE_FILE="${ROOT_DIR}/infrastructure/compose/docker-compose.qep-postgres.yml"

if ! command -v docker >/dev/null 2>&1; then
  echo "Error: Docker CLI is required." >&2
  exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
  echo "Error: Docker Compose plugin is required." >&2
  exit 1
fi
if [[ ! -f "${ROOT_DIR}/.env" ]]; then
  echo "Error: .env not found. Copy .env.example to .env and set QEP_POSTGRES_PASSWORD." >&2
  exit 1
fi

exec docker compose --project-directory "${ROOT_DIR}" --project-name qep-platform-data -f "${COMPOSE_FILE}" "$@"

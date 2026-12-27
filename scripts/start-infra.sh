#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

if ! command -v docker >/dev/null 2>&1; then
  echo "Error: Docker CLI is required." >&2
  exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
  echo "Error: Docker Compose plugin is required." >&2
  exit 1
fi
if [[ ! -f .env ]]; then
  echo "Error: .env not found. Create it with: cp .env.example .env" >&2
  exit 1
fi

set -a
source .env
set +a

bash ./scripts/prepare-db-init.sh

echo "Starting MySQL and Redis..."
docker compose up -d --wait --wait-timeout 150 mysql redis

echo
docker compose ps
echo
echo "Infrastructure is ready."
echo "MySQL from host: 127.0.0.1:${MYSQL_HOST_PORT:-3307}"
echo "Redis from host: 127.0.0.1:${REDIS_HOST_PORT:-6380}"
echo "Inside Docker network use mysql:3306 and redis:6379."

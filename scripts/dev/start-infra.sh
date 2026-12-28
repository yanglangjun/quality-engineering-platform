#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${ROOT_DIR}"

if [[ ! -f .env ]]; then
  echo "Error: .env not found. Create it with: cp .env.example .env" >&2
  exit 1
fi

set -a
source .env
set +a

bash "${ROOT_DIR}/scripts/integrations/ruoyi/prepare-db-init.sh"

echo "Starting MySQL and Redis..."
bash "${ROOT_DIR}/scripts/dev/compose.sh" up -d --wait --wait-timeout 150 mysql redis

echo
bash "${ROOT_DIR}/scripts/dev/compose.sh" ps
echo
echo "Infrastructure is ready."
echo "MySQL from host: 127.0.0.1:${MYSQL_HOST_PORT:-3307}"
echo "Redis from host: 127.0.0.1:${REDIS_HOST_PORT:-6380}"
echo "Inside Docker network use mysql:3306 and redis:6379."

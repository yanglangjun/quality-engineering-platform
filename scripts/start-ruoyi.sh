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
if [[ ! -f .workspace/ruoyi-vue/pom.xml ]]; then
  echo "Error: RuoYi source not found. Run: bash scripts/bootstrap-ruoyi.sh" >&2
  exit 1
fi

echo "Building the RuoYi image and starting the application..."
docker compose up -d --build ruoyi

echo
docker compose ps ruoyi
echo
echo "RuoYi container startup requested."
echo "Application URL: http://localhost:${RUOYI_HOST_PORT:-8080}"
echo "Follow logs with: docker compose logs -f ruoyi"

#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
cd "${ROOT_DIR}"

BASELINE_FILE="${ROOT_DIR}/.workspace/ruoyi-baseline.txt"
RUOYI_DIR="${ROOT_DIR}/.workspace/ruoyi"
EXPECTED_REPOSITORY="https://gitee.com/y_project/RuoYi-Vue.git"
EXPECTED_BRANCH="springboot3"
EXPECTED_COMMIT="72973e0687b1aa371c942cc7d7727c2f4d5635ce"

if [[ ! -f "${BASELINE_FILE}" || ( ! -f "${RUOYI_DIR}/.git" && ! -d "${RUOYI_DIR}/.git" ) ]]; then
  echo "Error: pinned RuoYi checkout/baseline not found. Run: bash scripts/integrations/ruoyi/bootstrap.sh" >&2
  exit 1
fi

BASELINE_REPOSITORY="$(sed -n 's/^repository=//p' "${BASELINE_FILE}")"
BASELINE_BRANCH="$(sed -n 's/^branch=//p' "${BASELINE_FILE}")"
BASELINE_COMMIT="$(sed -n 's/^commit=//p' "${BASELINE_FILE}")"
REMOTE_URL="$(git -C "${RUOYI_DIR}" remote get-url origin)"
CHECKED_OUT_COMMIT="$(git -C "${RUOYI_DIR}" rev-parse HEAD)"

if [[ "${BASELINE_REPOSITORY}" != "${EXPECTED_REPOSITORY}" || "${REMOTE_URL}" != "${EXPECTED_REPOSITORY}" ]]; then
  echo "Error: RuoYi repository does not match the pinned upstream baseline." >&2
  exit 1
fi
if [[ "${BASELINE_BRANCH}" != "${EXPECTED_BRANCH}" ]]; then
  echo "Error: baseline branch provenance does not match ${EXPECTED_BRANCH}." >&2
  exit 1
fi
if [[ "${BASELINE_COMMIT}" != "${EXPECTED_COMMIT}" || "${CHECKED_OUT_COMMIT}" != "${EXPECTED_COMMIT}" ]]; then
  echo "Error: RuoYi checkout is not at pinned commit ${EXPECTED_COMMIT}." >&2
  echo "Recorded: ${BASELINE_COMMIT}; checked out: ${CHECKED_OUT_COMMIT}" >&2
  exit 1
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "Error: Docker CLI is required." >&2
  exit 1
fi
if [[ ! -f .env ]]; then
  echo "Error: .env not found. Create it with: cp .env.example .env" >&2
  exit 1
fi

echo "Building the pinned RuoYi image and starting the application..."
bash "${ROOT_DIR}/scripts/dev/compose.sh" up -d --build ruoyi

echo
bash "${ROOT_DIR}/scripts/dev/compose.sh" ps ruoyi
echo
echo "RuoYi container startup requested."
echo "Application URL: http://localhost:${RUOYI_HOST_PORT:-8080}"
echo "Follow logs with: bash scripts/dev/compose.sh logs -f ruoyi"

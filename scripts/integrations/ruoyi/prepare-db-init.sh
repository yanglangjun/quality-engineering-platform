#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
RUOYI_DIR="${ROOT_DIR}/.workspace/ruoyi"
SQL_DIR="${RUOYI_DIR}/sql"
INIT_DIR="${ROOT_DIR}/.workspace/docker/mysql/init"

if [[ ! -d "${SQL_DIR}" ]]; then
  echo "Error: RuoYi SQL directory not found: ${SQL_DIR}" >&2
  echo "Run bash scripts/integrations/ruoyi/bootstrap.sh first." >&2
  exit 1
fi

mapfile -t MAIN_SQL_FILES < <(find "${SQL_DIR}" -maxdepth 1 -type f -name 'ry_*.sql' -print | sort)
if [[ ${#MAIN_SQL_FILES[@]} -ne 1 ]]; then
  echo "Error: expected exactly one ry_*.sql file in ${SQL_DIR}; found ${#MAIN_SQL_FILES[@]}." >&2
  printf 'Found: %s\n' "${MAIN_SQL_FILES[@]:-<none>}" >&2
  exit 1
fi

QUARTZ_SQL="${SQL_DIR}/quartz.sql"
if [[ ! -f "${QUARTZ_SQL}" ]]; then
  echo "Error: Quartz SQL file not found: ${QUARTZ_SQL}" >&2
  exit 1
fi

mkdir -p "${INIT_DIR}"
find "${INIT_DIR}" -maxdepth 1 -type f -delete
install -m 0644 "${MAIN_SQL_FILES[0]}" "${INIT_DIR}/01-ruoyi.sql"
install -m 0644 "${QUARTZ_SQL}" "${INIT_DIR}/02-quartz.sql"

echo "Prepared MySQL first-initialization scripts:"
echo "  01-ruoyi.sql  <- ${MAIN_SQL_FILES[0]##*/}"
echo "  02-quartz.sql <- quartz.sql"
echo "Staging directory: ${INIT_DIR}"
echo "Note: MySQL executes these scripts only when its data volume is initialized for the first time."

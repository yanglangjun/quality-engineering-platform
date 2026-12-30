#!/usr/bin/env bash
set -Eeuo pipefail

REPO_URL="https://gitee.com/y_project/RuoYi-Vue.git"
PINNED_BRANCH="springboot3"
PINNED_COMMIT="72973e0687b1aa371c942cc7d7727c2f4d5635ce"
DEFAULT_DEST=".workspace/ruoyi"

usage() {
  cat <<'EOF'
Usage:
  bash scripts/integrations/ruoyi/bootstrap.sh [--dest PATH]

Fetch the pinned RuoYi-Vue Spring Boot 3 commit into a local workspace.
The upstream source is kept outside the platform's tracked source tree.

Options:
  --dest PATH     Destination directory (default: .workspace/ruoyi)
  -h, --help      Show this help

The source baseline is intentionally pinned. To update it, change the reviewed
PINNED_COMMIT in this script and docs/TARGET_BASELINE.md together.
EOF
}

DEST="${DEFAULT_DEST}"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dest)
      [[ $# -ge 2 ]] || { echo "Error: --dest requires a path." >&2; exit 2; }
      DEST="$2"; shift 2 ;;
    -h|--help)
      usage; exit 0 ;;
    *)
      echo "Error: unknown argument: $1" >&2
      usage >&2
      exit 2 ;;
  esac
done

command -v git >/dev/null 2>&1 || {
  echo "Error: Git is required. Install Git and retry." >&2
  exit 1
}

if [[ -e "${DEST}" ]]; then
  echo "Error: destination already exists: ${DEST}" >&2
  echo "To avoid overwriting local work, move it or choose another --dest path." >&2
  exit 1
fi

PARENT_DIR="$(dirname "${DEST}")"
TEMP_DEST="${DEST}.bootstrap-tmp-$$"
METADATA_FILE="${PARENT_DIR}/ruoyi-baseline.txt"
TEMP_METADATA="${METADATA_FILE}.tmp-$$"
mkdir -p "${PARENT_DIR}"
trap 'rm -rf "$TEMP_DEST"; rm -f "$TEMP_METADATA"' EXIT

git init --quiet "${TEMP_DEST}"
git -C "${TEMP_DEST}" remote add origin "${REPO_URL}"

echo "Fetching pinned RuoYi-Vue commit ${PINNED_COMMIT}..."
git -C "${TEMP_DEST}" fetch --depth 1 origin "${PINNED_COMMIT}"
git -C "${TEMP_DEST}" checkout --quiet --detach FETCH_HEAD

ACTUAL_COMMIT="$(git -C "${TEMP_DEST}" rev-parse HEAD)"
if [[ "${ACTUAL_COMMIT}" != "${PINNED_COMMIT}" ]]; then
  echo "Error: fetched commit mismatch; expected ${PINNED_COMMIT}, got ${ACTUAL_COMMIT}." >&2
  exit 1
fi

mv "${TEMP_DEST}" "${DEST}"
{
  echo "repository=${REPO_URL}"
  echo "branch=${PINNED_BRANCH}"
  echo "commit=${PINNED_COMMIT}"
  echo "cloned_at=$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
  echo "path=${DEST}"
} > "${TEMP_METADATA}"
mv "${TEMP_METADATA}" "${METADATA_FILE}"

echo
echo "Pinned RuoYi-Vue checkout is ready."
echo "Path:       ${DEST}"
echo "Branch:     ${PINNED_BRANCH} (detached checkout)"
echo "Commit:     ${PINNED_COMMIT}"
echo "Baseline:   ${METADATA_FILE}"
echo
echo "Next: inspect the POM files and database/Redis configuration before starting the application."

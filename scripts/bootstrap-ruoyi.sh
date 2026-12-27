#!/usr/bin/env bash
set -Eeuo pipefail

REPO_URL="https://gitee.com/y_project/RuoYi-Vue.git"
DEFAULT_BRANCH="springboot3"
DEFAULT_DEST=".workspace/ruoyi-vue"

usage() {
  cat <<'EOF'
Usage:
  ./scripts/bootstrap-ruoyi.sh [--dest PATH] [--branch NAME]

Clone the selected RuoYi-Vue branch into a local workspace.
The upstream source is kept outside the platform's tracked source tree.

Options:
  --dest PATH     Destination directory (default: .workspace/ruoyi-vue)
  --branch NAME   Git branch to clone (default: springboot3)
  -h, --help      Show this help

Requirements:
  - Git
  - Network access to gitee.com
EOF
}

DEST="$DEFAULT_DEST"
BRANCH="$DEFAULT_BRANCH"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dest)
      [[ $# -ge 2 ]] || { echo "Error: --dest requires a path." >&2; exit 2; }
      DEST="$2"; shift 2 ;;
    --branch)
      [[ $# -ge 2 ]] || { echo "Error: --branch requires a name." >&2; exit 2; }
      BRANCH="$2"; shift 2 ;;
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

if [[ -e "$DEST" ]]; then
  echo "Error: destination already exists: $DEST" >&2
  echo "To avoid overwriting local work, move it or choose another --dest path." >&2
  exit 1
fi

PARENT_DIR="$(dirname "$DEST")"
mkdir -p "$PARENT_DIR"

echo "Cloning RuoYi-Vue branch '$BRANCH'..."
git clone --depth 1 --single-branch --branch "$BRANCH" "$REPO_URL" "$DEST"

COMMIT_SHA="$(git -C "$DEST" rev-parse HEAD)"
CHECKED_OUT_BRANCH="$(git -C "$DEST" branch --show-current)"
METADATA_FILE="$PARENT_DIR/ruoyi-baseline.txt"

{
  echo "repository=$REPO_URL"
  echo "branch=$CHECKED_OUT_BRANCH"
  echo "commit=$COMMIT_SHA"
  echo "cloned_at=$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
  echo "path=$DEST"
} > "$METADATA_FILE"

echo
echo "RuoYi-Vue is ready."
echo "Path:       $DEST"
echo "Branch:     $CHECKED_OUT_BRANCH"
echo "Commit:     $COMMIT_SHA"
echo "Baseline:   $METADATA_FILE"
echo
echo "Next: inspect the POM files and database/Redis configuration before starting the application."

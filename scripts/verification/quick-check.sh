#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || {
  echo "ERROR: not inside a Git repository." >&2
  exit 2
}
cd "$ROOT"

BASE_REF="${1:-HEAD^}"
if ! git rev-parse --verify "$BASE_REF^{commit}" >/dev/null 2>&1; then
  echo "ERROR: base commit '$BASE_REF' is not available. Pass the parent SHA explicitly." >&2
  exit 2
fi

mapfile -t CHANGED_FILES < <(
  {
    git diff --name-only "$BASE_REF" HEAD
    git diff --name-only
    git diff --cached --name-only
  } | sed '/^$/d' | sort -u
)

if [[ ${#CHANGED_FILES[@]} -eq 0 ]]; then
  echo "No changed files found between $BASE_REF and HEAD or in the worktree."
  echo "L1_RESULT=PASS"
  exit 0
fi

echo "L1 target: $(git rev-parse HEAD)"
echo "Base: $BASE_REF"
echo "Changed files:"
printf '  %s\n' "${CHANGED_FILES[@]}"

git diff --check "$BASE_REF" HEAD
git diff --check
git diff --cached --check

BACKEND_DIR="$ROOT/backend/quality-engine"
PYTHON=""
for candidate in "$BACKEND_DIR/.venv/bin/python" "$ROOT/.venv/bin/python"; do
  if [[ -x "$candidate" ]]; then
    PYTHON="$candidate"
    break
  fi
done
if [[ -z "$PYTHON" ]]; then
  PYTHON="$(command -v python3 || true)"
fi

PYTHON_FILES=()
SHELL_FILES=()
PYTEST_FILES=()
BACKEND_SOURCE_CHANGED=0
for path in "${CHANGED_FILES[@]}"; do
  if [[ ! -f "$ROOT/$path" ]]; then
    echo "Skipping syntax/test checks for deleted or non-file path: $path"
    continue
  fi
  case "$path" in
    *.sh)
      SHELL_FILES+=("$path")
      ;;
    *.py)
      PYTHON_FILES+=("$path")
      case "$path" in
        backend/quality-engine/tests/*.py|backend/quality-engine/tests/**/*.py)
          PYTEST_FILES+=("${path#backend/quality-engine/}")
          ;;
        backend/quality-engine/src/*.py|backend/quality-engine/src/**/*.py)
          BACKEND_SOURCE_CHANGED=1
          ;;
      esac
      ;;
    backend/quality-engine/pyproject.toml)
      BACKEND_SOURCE_CHANGED=1
      ;;
  esac
done

if [[ ${#SHELL_FILES[@]} -gt 0 ]]; then
  echo "Checking Bash syntax..."
  for path in "${SHELL_FILES[@]}"; do
    bash -n "$ROOT/$path"
    echo "  PASS $path"
  done
fi

if [[ ${#PYTHON_FILES[@]} -gt 0 ]]; then
  if [[ -z "$PYTHON" ]]; then
    echo "ERROR: Python 3 is required to compile changed Python files." >&2
    exit 4
  fi
  echo "Compiling changed Python files with $PYTHON..."
  for path in "${PYTHON_FILES[@]}"; do
    "$PYTHON" -m py_compile "$ROOT/$path"
    echo "  PASS $path"
  done
fi

if [[ ${#PYTEST_FILES[@]} -gt 0 ]]; then
  if [[ -z "$PYTHON" ]] || ! "$PYTHON" -c 'import pytest' >/dev/null 2>&1; then
    echo "ERROR: changed test files require pytest. Prepare the backend environment:" >&2
    echo "  cd backend/quality-engine && python3 -m venv .venv" >&2
    echo "  .venv/bin/python -m pip install -e '.[dev]'" >&2
    exit 5
  fi
  echo "Running focused tests for changed test files..."
  (cd "$BACKEND_DIR" && "$PYTHON" -m pytest -q "${PYTEST_FILES[@]}")
fi

if [[ "$BACKEND_SOURCE_CHANGED" -eq 1 ]]; then
  echo "L2_REQUIRED=backend-core"
  echo "Backend source or packaging changed; run the backend-core profile before completing this development batch."
fi

echo "L1_RESULT=PASS"

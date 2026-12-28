#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || {
  echo "ERROR: not inside a Git repository." >&2
  exit 2
}
cd "$ROOT"

STATE_DIR="$(git rev-parse --git-path qe-verification)"
RUN_FILE="$STATE_DIR/current-run"
STATUS_FILE="$STATE_DIR/test-status"
if [[ ! -f "$RUN_FILE" ]]; then
  echo "ERROR: run preflight.sh first." >&2
  exit 3
fi

# Generated locally by preflight.sh inside .git.
# shellcheck disable=SC1090
source "$RUN_FILE"

CURRENT_SHA="$(git rev-parse HEAD)"
if [[ "$CURRENT_SHA" != "$TARGET_SHA" ]]; then
  echo "BLOCKED: HEAD changed after preflight ($TARGET_SHA -> $CURRENT_SHA)." >&2
  exit 11
fi

write_test_status() {
  local exit_value="$1"
  local tmp="$STATUS_FILE.tmp.${BASHPID}"
  { printf 'STATUS_TARGET_SHA=%q\n' "$TARGET_SHA"; printf 'TEST_EXIT=%q\n' "$exit_value"; } > "$tmp"
  mv "$tmp" "$STATUS_FILE"
}
write_test_status "NOT_RUN"

ARTIFACT_DIR="${TMPDIR:-/tmp}/qe-verification/$TARGET_SHA"
mkdir -p "$ARTIFACT_DIR"
LOG_FILE="$ARTIFACT_DIR/pytest.log"
BACKEND_DIR="$ROOT/backend/quality-engine"

PYTHON=""
for candidate in \
  "$BACKEND_DIR/.venv/bin/python" \
  "$ROOT/.venv/bin/python"; do
  if [[ -x "$candidate" ]]; then
    PYTHON="$candidate"
    break
  fi
done
if [[ -z "$PYTHON" ]]; then
  PYTHON="$(command -v python3 || true)"
fi

if [[ -z "$PYTHON" || ! -x "$PYTHON" ]]; then
  echo "ERROR: Python 3 interpreter not found." >&2
  write_test_status 4
  exit 4
fi
if [[ ! -d "$BACKEND_DIR/tests" ]]; then
  echo "ERROR: backend/quality-engine/tests directory is missing." >&2
  write_test_status 4
  exit 4
fi
if ! "$PYTHON" -c 'import pytest' >/dev/null 2>&1; then
  echo "ERROR: pytest is not installed in the selected interpreter: $PYTHON" >&2
  echo "Prepare the backend environment with:" >&2
  echo "  cd backend/quality-engine" >&2
  echo "  python3 -m venv .venv" >&2
  echo "  .venv/bin/python -m pip install -e '.[dev]'" >&2
  echo "Then rerun: bash scripts/verification/run-tests.sh" >&2
  write_test_status 5
  exit 5
fi

echo "Commit: $TARGET_SHA"
echo "Python: $PYTHON"
echo "Backend: $BACKEND_DIR"
echo "Artifacts: $ARTIFACT_DIR"
echo "Running quality-engine test suite..."
set +e
(cd "$BACKEND_DIR" && "$PYTHON" -m pytest -v) 2>&1 | tee "$LOG_FILE"
TEST_EXIT=${PIPESTATUS[0]}
set -e
write_test_status "$TEST_EXIT"
echo
if [[ "$TEST_EXIT" -eq 0 ]]; then
  echo "TEST_RESULT=PASS"
else
  echo "TEST_RESULT=FAIL"
  echo "See: $LOG_FILE"
fi
exit "$TEST_EXIT"

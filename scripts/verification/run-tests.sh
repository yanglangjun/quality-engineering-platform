#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || { echo "ERROR: not inside a Git repository." >&2; exit 2; }
cd "$ROOT"
STATE_DIR="$(git rev-parse --git-path qe-verification)"
RUN_FILE="$STATE_DIR/current-run"
if [[ ! -f "$RUN_FILE" ]]; then echo "ERROR: run preflight.sh first." >&2; exit 3; fi
# Generated locally by preflight.sh inside .git.
# shellcheck disable=SC1090
source "$RUN_FILE"
CURRENT_SHA="$(git rev-parse HEAD)"
if [[ "$CURRENT_SHA" != "$TARGET_SHA" ]]; then echo "BLOCKED: HEAD changed after preflight ($TARGET_SHA -> $CURRENT_SHA)." >&2; exit 11; fi
ARTIFACT_DIR="${TMPDIR:-/tmp}/qe-verification/$TARGET_SHA"
mkdir -p "$ARTIFACT_DIR"
LOG_FILE="$ARTIFACT_DIR/pytest.log"
STATUS_FILE="$STATE_DIR/test-status"
BACKEND_DIR="$ROOT/backend/quality-engine"
if [[ -x "$BACKEND_DIR/.venv/bin/python" ]]; then PYTHON="$BACKEND_DIR/.venv/bin/python"; else PYTHON="$(command -v python3 || true)"; fi
if [[ -z "$PYTHON" || ! -x "$PYTHON" ]]; then echo "ERROR: Python 3 interpreter not found." >&2; exit 4; fi
if [[ ! -d "$BACKEND_DIR/tests" ]]; then echo "ERROR: backend/quality-engine/tests directory is missing." >&2; exit 4; fi
echo "Commit: $TARGET_SHA"
echo "Python: $PYTHON"
echo "Backend: $BACKEND_DIR"
echo "Artifacts: $ARTIFACT_DIR"
echo "Running quality-engine test suite..."
set +e
(cd "$BACKEND_DIR" && "$PYTHON" -m pytest -v) 2>&1 | tee "$LOG_FILE"
TEST_EXIT=${PIPESTATUS[0]}
set -e
printf '%s\n' "$TEST_EXIT" > "$STATUS_FILE"
echo
if [[ "$TEST_EXIT" -eq 0 ]]; then echo "TEST_RESULT=PASS"; else echo "TEST_RESULT=FAIL"; echo "See: $LOG_FILE"; fi
exit "$TEST_EXIT"

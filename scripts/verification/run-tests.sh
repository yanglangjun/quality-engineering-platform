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
if [[ -x "api-discovery/.venv/bin/python" ]]; then PYTHON="api-discovery/.venv/bin/python"; else PYTHON="python3"; fi
if [[ ! -x "$PYTHON" ]] && ! command -v "$PYTHON" >/dev/null 2>&1; then echo "ERROR: Python interpreter not found: $PYTHON" >&2; exit 4; fi
if [[ ! -d "api-discovery/tests" ]]; then echo "ERROR: api-discovery/tests directory is missing." >&2; exit 4; fi
echo "Commit: $TARGET_SHA"
echo "Python: $PYTHON"
echo "Artifacts: $ARTIFACT_DIR"
echo "Running API Discovery test suite..."
set +e
(cd api-discovery && "$ROOT/$PYTHON" -m pytest -v) 2>&1 | tee "$LOG_FILE"
TEST_EXIT=${PIPESTATUS[0]}
set -e
printf '%s\n' "$TEST_EXIT" > "$STATUS_FILE"
echo
if [[ "$TEST_EXIT" -eq 0 ]]; then echo "TEST_RESULT=PASS"; else echo "TEST_RESULT=FAIL"; echo "See: $LOG_FILE"; fi
exit "$TEST_EXIT"

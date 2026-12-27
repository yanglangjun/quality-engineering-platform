#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || { echo "ERROR: not inside a Git repository." >&2; exit 2; }
cd "$ROOT"
STATE_DIR="$(git rev-parse --git-path qe-verification)"
RUN_FILE="$STATE_DIR/current-run"
STATUS_FILE="$STATE_DIR/test-status"
BASELINE_FILE="$STATE_DIR/last-verified-commit"
if [[ ! -f "$RUN_FILE" ]]; then echo "ERROR: run preflight.sh first." >&2; exit 3; fi
# shellcheck disable=SC1090
source "$RUN_FILE"
CURRENT_SHA="$(git rev-parse HEAD)"
TEST_EXIT="NOT_RUN"
[[ -f "$STATUS_FILE" ]] && TEST_EXIT="$(cat "$STATUS_FILE")"
ARTIFACT_DIR="${TMPDIR:-/tmp}/qe-verification/$TARGET_SHA"
REPORT="$ARTIFACT_DIR/verification-report.md"
mkdir -p "$ARTIFACT_DIR"
WORKTREE_STATUS="$(git status --short)"
WORKTREE_CLEAN="yes"
[[ -z "$WORKTREE_STATUS" ]] || WORKTREE_CLEAN="no"
if [[ "$CURRENT_SHA" != "$TARGET_SHA" ]]; then FINAL_RESULT="BLOCKED: HEAD changed during verification"
elif [[ "$TEST_EXIT" != "0" ]]; then FINAL_RESULT="NOT PASSED: tests failed or were not run"
elif [[ "$WORKTREE_CLEAN" != "yes" ]]; then FINAL_RESULT="NOT PASSED: working tree is not clean"
else FINAL_RESULT="PASSED"; printf '%s\n' "$TARGET_SHA" > "$BASELINE_FILE"; fi
{
  echo "# Verification Report"; echo
  echo "- Result: **$FINAL_RESULT**"
  echo "- Commit SHA: `$TARGET_SHA`"
  echo "- Current HEAD: `$CURRENT_SHA`"
  echo "- Previous verified baseline: ${BASELINE_SHA:-not established}"
  echo "- Test exit code: $TEST_EXIT"
  echo "- Worktree clean after validation: $WORKTREE_CLEAN"
  echo "- Artifact directory: `$ARTIFACT_DIR`"; echo
  echo "## Git status"
  if [[ -n "$WORKTREE_STATUS" ]]; then printf '\n```text\n%s\n```\n' "$WORKTREE_STATUS"; else echo "Clean."; fi
  echo; echo "## Test log"
  if [[ -f "$ARTIFACT_DIR/pytest.log" ]]; then echo "- `$ARTIFACT_DIR/pytest.log`"; else echo "- No pytest log was produced."; fi
  echo; echo "## Scope and limitations"
  echo "- This first-stage runner executes the existing API Discovery pytest suite."
  echo "- RuoYi functional/API discovery checks are not automated by this script yet; report them separately when implemented."
  echo "- No maintained project source, test, configuration, or documentation files are intended to be modified by these scripts."
} > "$REPORT"
echo "$FINAL_RESULT"
echo "Report: $REPORT"
echo "Worktree clean: $WORKTREE_CLEAN"
[[ "$FINAL_RESULT" == "PASSED" ]]

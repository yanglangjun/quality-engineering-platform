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
BASELINE_FILE="$STATE_DIR/last-verified-commit"

if [[ ! -f "$RUN_FILE" ]]; then
  echo "ERROR: run preflight.sh first." >&2
  exit 3
fi

# Generated locally by preflight.sh inside .git.
# shellcheck disable=SC1090
source "$RUN_FILE"

CURRENT_SHA="$(git rev-parse HEAD)"
STATUS_TARGET_SHA=""
TEST_EXIT="NOT_RUN"
if [[ -f "$STATUS_FILE" ]]; then
  # Generated locally by preflight.sh/run-tests.sh.
  # shellcheck disable=SC1090
  source "$STATUS_FILE"
fi

ARTIFACT_DIR="${TMPDIR:-/tmp}/qe-verification/$TARGET_SHA"
REPORT="$ARTIFACT_DIR/verification-report.md"
mkdir -p "$ARTIFACT_DIR"

WORKTREE_STATUS="$(git status --short)"
WORKTREE_CLEAN="yes"
if [[ -n "$WORKTREE_STATUS" ]]; then WORKTREE_CLEAN="no"; fi

if [[ "$CURRENT_SHA" != "$TARGET_SHA" ]]; then
  FINAL_RESULT="BLOCKED: HEAD changed during verification"
elif [[ "$STATUS_TARGET_SHA" != "$TARGET_SHA" ]]; then
  FINAL_RESULT="NOT PASSED: test evidence is missing or belongs to another commit"
elif [[ "$TEST_EXIT" != "0" ]]; then
  FINAL_RESULT="NOT PASSED: tests failed or were not run"
elif [[ "$WORKTREE_CLEAN" != "yes" ]]; then
  FINAL_RESULT="NOT PASSED: working tree is not clean"
else
  FINAL_RESULT="PASSED"
fi

# Escape Markdown backticks so Bash does not interpret them as command substitutions.
{
  printf '%s\n' "# Verification Report" ""
  printf '%s\n' "- Result: **$FINAL_RESULT**"
  printf '%s\n' "- Commit SHA: \`$TARGET_SHA\`"
  printf '%s\n' "- Current HEAD: \`$CURRENT_SHA\`"
  printf '%s\n' "- Previous verified baseline: ${BASELINE_SHA:-not established}"
  printf '%s\n' "- Test evidence target SHA: ${STATUS_TARGET_SHA:-missing}"
  printf '%s\n' "- Test exit code: $TEST_EXIT"
  printf '%s\n' "- Worktree clean after validation: $WORKTREE_CLEAN"
  printf '%s\n' "- Artifact directory: \`$ARTIFACT_DIR\`" ""
  printf '%s\n' "## Git status"
  if [[ -n "$WORKTREE_STATUS" ]]; then
    printf '\n```text\n%s\n```\n' "$WORKTREE_STATUS"
  else
    printf '%s\n' "Clean."
  fi
  printf '%s\n' "" "## Test log"
  if [[ -f "$ARTIFACT_DIR/pytest.log" ]]; then
    printf '%s\n' "- \`$ARTIFACT_DIR/pytest.log\`"
  else
    printf '%s\n' "- No pytest log was produced."
  fi
  printf '%s\n' "" "## Scope and limitations"
  printf '%s\n' "- This first-stage runner executes the existing API Discovery pytest suite."
  printf '%s\n' "- The real RuoYi runtime integration probe is opt-in and must be run separately when the fixture is available."
  printf '%s\n' "- No maintained project source, test, configuration, or documentation files are intended to be modified by these scripts."
} > "$REPORT"

# Advance the baseline only after report generation succeeds and all checks pass.
if [[ "$FINAL_RESULT" == "PASSED" ]]; then
  printf '%s\n' "$TARGET_SHA" > "$BASELINE_FILE"
fi

echo "$FINAL_RESULT"
echo "Report: $REPORT"
echo "Worktree clean: $WORKTREE_CLEAN"

[[ "$FINAL_RESULT" == "PASSED" ]]

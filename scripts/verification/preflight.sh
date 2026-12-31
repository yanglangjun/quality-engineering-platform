#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || { echo "ERROR: not inside a Git repository." >&2; exit 2; }
cd "$ROOT"
BRANCH="$(git branch --show-current)"
if [[ "$BRANCH" != "main" ]]; then echo "BLOCKED: expected branch 'main', current branch is '$BRANCH'." >&2; exit 10; fi
if [[ -n "$(git status --porcelain)" ]]; then echo "BLOCKED: working tree is not clean. Nothing was changed or overwritten." >&2; git status --short; exit 10; fi
STATE_DIR="$(git rev-parse --git-path qe-verification)"
mkdir -p "$STATE_DIR"
# Invalidate prior test evidence before any new preflight work, including a pull that may fail.
rm -f "$STATE_DIR/test-status"
echo "== Pull latest main =="
git pull --ff-only origin main
TARGET_SHA="$(git rev-parse HEAD)"

# When supplied, bind preflight to the exact commit requested by /verify-commit.
REQUESTED_TARGET_SHA="${1:-}"
if [[ -n "$REQUESTED_TARGET_SHA" && "$TARGET_SHA" != "$REQUESTED_TARGET_SHA" ]]; then
  echo "BLOCKED: requested target SHA does not match updated origin/main (requested $REQUESTED_TARGET_SHA, current $TARGET_SHA)." >&2
  exit 11
fi

BASELINE_FILE="$STATE_DIR/last-verified-commit"
RUN_FILE="$STATE_DIR/current-run"
STATUS_FILE="$STATE_DIR/test-status"
BASELINE_SHA=""
if [[ -f "$BASELINE_FILE" ]]; then
  BASELINE_SHA="$(tr -d '[:space:]' < "$BASELINE_FILE")"
  if ! git cat-file -e "${BASELINE_SHA}^{commit}" 2>/dev/null; then echo "BLOCKED: saved verification baseline is not a valid local commit: $BASELINE_SHA" >&2; exit 11; fi
  if ! git merge-base --is-ancestor "$BASELINE_SHA" "$TARGET_SHA"; then echo "BLOCKED: saved baseline is not an ancestor of HEAD. Manual review required." >&2; exit 11; fi
fi

# Restart the local QEP Web instance only after the pull and exact-target check.
# This script is intentionally local-only and is not tracked in the repository.
RESTART_SCRIPT="$ROOT/restart-qe-platform-web.sh"
if [[ ! -f "$RESTART_SCRIPT" ]]; then
  echo "ERROR: QEP restart script not found: $RESTART_SCRIPT" >&2
  exit 12
fi
echo "== Restart QEP Web =="
if ! bash "$RESTART_SCRIPT"; then
  echo "ERROR: QEP Web restart script failed; verification must not continue." >&2
  exit 12
fi
echo "QEP_WEB_RESTART=OK"
{ printf 'TARGET_SHA=%q\n' "$TARGET_SHA"; printf 'BASELINE_SHA=%q\n' "$BASELINE_SHA"; printf 'BRANCH=%q\n' "$BRANCH"; } > "$RUN_FILE"
# Reset test evidence for every preflight and bind it to this exact target.
STATUS_TMP="$STATUS_FILE.tmp.${BASHPID}"
{ printf 'STATUS_TARGET_SHA=%q\n' "$TARGET_SHA"; printf 'TEST_EXIT=%q\n' "NOT_RUN"; } > "$STATUS_TMP"
mv "$STATUS_TMP" "$STATUS_FILE"
echo
echo "VERIFICATION_TARGET=$TARGET_SHA"
if [[ -n "$BASELINE_SHA" ]]; then echo "CHANGES_SINCE_BASELINE:"; git diff --name-status "$BASELINE_SHA" "$TARGET_SHA"; else echo "NO_VERIFIED_BASELINE: first run will execute the full available test suite."; echo "CHANGES_IN_LATEST_COMMIT:"; git diff-tree --no-commit-id --name-status -r "$TARGET_SHA"; fi
echo
echo "Preflight passed. Run the test script next."

#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || {
  echo "ERROR: not inside a Git repository." >&2
  exit 2
}
cd "$ROOT"
BACKEND_DIR="$ROOT/backend/quality-engine"

usage() {
  cat <<'USAGE'
Usage: bash scripts/verification/run-integration.sh <profile>

Profiles:
  backend-core    Run the complete default quality-engine pytest suite.
  docker-executor Run the opt-in real-Docker executor integration tests.
  ruoyi-runtime   Run the opt-in real-RuoYi runtime integration test.

The Docker and RuoYi profiles require prebuilt local images and running services.
They never pull images or modify the RuoYi fixture.
USAGE
}

PROFILE="${1:-}"
if [[ "$PROFILE" == "--help" || "$PROFILE" == "-h" || -z "$PROFILE" ]]; then
  usage
  [[ -n "$PROFILE" ]] && exit 0
  exit 2
fi

case "$PROFILE" in
  backend-core|docker-executor|ruoyi-runtime) ;;
  *)
    echo "ERROR: unknown L2 profile '$PROFILE'." >&2
    usage >&2
    exit 2
    ;;
esac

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
if [[ -z "$PYTHON" || ! -x "$PYTHON" ]]; then
  echo "ERROR: Python 3 interpreter not found." >&2
  exit 4
fi
if ! "$PYTHON" -c 'import pytest' >/dev/null 2>&1; then
  echo "ERROR: pytest is not installed in $PYTHON." >&2
  echo "Prepare it with: cd backend/quality-engine && python3 -m venv .venv && .venv/bin/python -m pip install -e '.[dev]'" >&2
  exit 5
fi



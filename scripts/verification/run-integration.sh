#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
BACKEND_DIR="$ROOT/backend/quality-engine"
PYTHON=""
for candidate in "$BACKEND_DIR/.venv/bin/python" "$ROOT/.venv/bin/python"; do
  if [[ -x "$candidate" ]]; then PYTHON="$candidate"; break; fi
done
if [[ -z "$PYTHON" ]]; then PYTHON="$(command -v python3 || true)"; fi
if [[ -z "$PYTHON" || ! -x "$PYTHON" ]]; then
  echo "ERROR: Python 3 interpreter not found." >&2
  exit 4
fi
if [[ "${1:-}" != "backend-core" ]]; then
  echo "Usage: bash scripts/verification/run-integration.sh backend-core" >&2
  exit 2
fi
(cd "$BACKEND_DIR" && "$PYTHON" -m pytest -v)

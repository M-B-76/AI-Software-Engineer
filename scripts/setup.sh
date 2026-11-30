#!/usr/bin/env bash
# One-shot local setup: checks prerequisites, creates a Python virtualenv in
# .venv with the backend installed in editable mode (plus dev tools), and
# installs the frontend's npm dependencies.
#
# Usage: scripts/setup.sh
# Run from anywhere; paths are resolved relative to the repository root.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

fail() { echo "error: $*" >&2; exit 1; }

# Actually run each candidate rather than just checking it's on PATH: on
# Windows, "python3" is often a Microsoft Store stub that exists but fails.
python_ok() { "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; }
PYTHON="${PYTHON:-}"
if [[ -n "$PYTHON" ]]; then
  python_ok "$PYTHON" || fail "PYTHON=$PYTHON is not a working Python 3.11+"
else
  for candidate in python3 python py; do
    if python_ok "$candidate"; then PYTHON="$candidate"; break; fi
  done
  [[ -n "$PYTHON" ]] || fail "Python 3.11+ is required (set PYTHON=/path/to/python to override)"
fi

command -v git >/dev/null 2>&1 || fail "git is required on PATH (indexing clones repositories with it)"
command -v npm >/dev/null 2>&1 || fail "Node.js 20+ and npm are required for the frontend"
NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
[[ "$NODE_MAJOR" -ge 20 ]] || fail "Node.js 20+ is required, found $(node --version)"

echo "== Backend: creating .venv and installing (editable, with dev extras) =="
[[ -d .venv ]] || "$PYTHON" -m venv .venv
if [[ -f .venv/Scripts/python.exe ]]; then VENV_PYTHON=.venv/Scripts/python.exe; else VENV_PYTHON=.venv/bin/python; fi
"$VENV_PYTHON" -m pip install --quiet --upgrade pip
"$VENV_PYTHON" -m pip install --quiet -e ".[dev]"

echo "== Frontend: installing npm dependencies =="
(cd frontend && npm ci)

if [[ -f .venv/Scripts/activate ]]; then ACTIVATE=.venv/Scripts/activate; else ACTIVATE=.venv/bin/activate; fi
cat <<MSG

Setup complete. Next steps:

  # terminal 1 - backend on http://localhost:8000
  source $ACTIVATE
  python -m uvicorn ai_software_engineer.api.app:app --reload

  # terminal 2 - frontend on http://localhost:5173
  cd frontend && npm run dev

Chat (/ask) additionally needs Ollama: https://ollama.com, then 'ollama pull qwen2.5:7b'.
MSG

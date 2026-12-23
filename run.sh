#!/usr/bin/env bash
# Builds the screens and opens BenchCraft. Pass --browser to skip the desktop window.
set -euo pipefail
cd "$(dirname "$0")"
[ -d .venv ] || { python3 -m venv --system-site-packages .venv; .venv/bin/pip install -q -r requirements.txt; }
(cd frontend && { [ -d node_modules ] || npm install --silent; } && npm run --silent build)
PYTHONPATH=backend exec .venv/bin/python -m benchcraft "$@"

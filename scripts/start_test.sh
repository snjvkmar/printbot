#!/usr/bin/env bash
# Start the app on this computer for testing (port 8000 unless PORT is set).
# Reads .env if it exists. Without ANTHROPIC_API_KEY it runs in demo mode (only the saved demo requests work).
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .venv/bin/activate ] && source .venv/bin/activate
if [ -f .env ]; then set -a; source .env; set +a; fi
if [ -z "${ANTHROPIC_API_KEY:-}" ] && [ -z "${LLM_FIXTURES:-}" ]; then
  echo "No ANTHROPIC_API_KEY found: demo mode (only the saved demo requests work)."
  export LLM_FIXTURES=replay
fi
exec python -m uvicorn app.main:app --host 127.0.0.1 --port "${PORT:-8000}"

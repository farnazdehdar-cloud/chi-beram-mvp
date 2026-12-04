#!/bin/bash
# Chi Beram MVP 1.2 — local-only, starts the server and opens the browser.
set -e
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo 'Python 3 نصب نیست. ابتدا Python 3 را نصب کن.'
  read -r -p 'Enter برای خروج...' _
  exit 1
fi
if ! python3 -c 'import jsonschema' >/dev/null 2>&1; then
  echo 'در حال نصب کتابخانه مورد نیاز...'
  python3 -m pip install -r requirements.txt
fi
if [ -z "${LLM_PROVIDER:-}" ]; then export LLM_PROVIDER=openrouter; fi
if [ "$LLM_PROVIDER" = "openrouter" ]; then
  if [ -z "${OPENROUTER_MODEL:-}" ]; then export OPENROUTER_MODEL='openai/gpt-4o-mini'; fi
  if [ -z "${OPENROUTER_API_KEY:-}" ]; then
    echo 'کلید OpenRouter فقط در همین پنجره استفاده می‌شود و در فایل ذخیره نمی‌شود.'
    read -r -s -p 'OpenRouter API Key: ' OPENROUTER_API_KEY
    echo
    export OPENROUTER_API_KEY
  fi
fi
python3 server.py &
server_pid=$!
trap 'kill "$server_pid" 2>/dev/null || true' EXIT INT TERM
sleep 1
open 'http://127.0.0.1:8765/' 2>/dev/null || echo 'مرورگر را روی http://127.0.0.1:8765 باز کن.'
wait "$server_pid"

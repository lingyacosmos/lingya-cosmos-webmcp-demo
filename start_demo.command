#!/bin/bash

set -eu

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
URL="http://127.0.0.1:8770/"
LOG_FILE="${TMPDIR:-/tmp}/lingya-cosmos-webmcp-demo.log"
PYTHON="${COSMOS_PYTHON:-}"

if curl --silent --fail --max-time 1 "$URL" >/dev/null 2>&1; then
  open "$URL"
  exit 0
fi

if [ -n "$PYTHON" ] && [ ! -x "$PYTHON" ]; then
  osascript -e 'display alert "Unable to start LingYA Cosmos" message "COSMOS_PYTHON does not point to an executable Python 3 runtime."'
  exit 1
elif [ -z "$PYTHON" ] && command -v python3 >/dev/null 2>&1; then
  PYTHON="$(command -v python3)"
elif [ -z "$PYTHON" ]; then
  osascript -e 'display alert "Unable to start LingYA Cosmos" message "Python 3 was not found on this Mac."'
  exit 1
fi

cd "$PROJECT_DIR"
nohup "$PYTHON" -m cosmos_demo.web --host 127.0.0.1 --port 8770 >"$LOG_FILE" 2>&1 &

for _ in 1 2 3 4 5 6 7 8 9 10; do
  if curl --silent --fail --max-time 1 "$URL" >/dev/null 2>&1; then
    open "$URL"
    exit 0
  fi
  sleep 0.3
done

osascript -e 'display alert "LingYA Cosmos did not start" message "Please send the demo log to YaoChen for inspection."'
exit 1

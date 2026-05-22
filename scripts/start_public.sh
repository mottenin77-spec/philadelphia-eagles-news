#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ ! -x "bin/cloudflared" ]]; then
  echo "bin/cloudflared is missing. Download it from Cloudflare first."
  exit 1
fi

if ! curl -fsS http://127.0.0.1:8765 >/dev/null 2>&1; then
  python3 app.py --host 0.0.0.0 &
  APP_PID=$!
  trap 'kill "$APP_PID" 2>/dev/null || true' EXIT
  sleep 2
fi

bin/cloudflared tunnel --url http://127.0.0.1:8765 --no-autoupdate

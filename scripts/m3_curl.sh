#!/usr/bin/env bash
# Milestone 3 without WhatsApp.
#  A) offline: print exactly what WhatsApp would receive
#  B) via the webhook: send a signed "inbox" message (server must be running; reply goes to WhatsApp
#     unless WA_DRY_RUN=1 is set in .env)
set -euo pipefail
cd "$(dirname "$0")/.."
echo "== A) .venv/bin/python -m app.cli inbox =="
.venv/bin/python -m app.cli inbox
if [[ "${1:-}" == "--webhook" ]]; then
  set -a; source .env; set +a
  BASE=${BASE:-http://127.0.0.1:8000}
  B=$(printf '{"entry":[{"changes":[{"value":{"messages":[{"id":"wamid.M3%s","from":"%s","type":"text","text":{"body":"inbox"}}]}}]}]}' "$(date +%s)" "$WA_ALLOWED_NUMBER")
  SIG=$(printf '%s' "$B" | openssl dgst -sha256 -hmac "$WA_APP_SECRET" | sed 's/^.* //')
  echo "== B) POST signed 'inbox' to $BASE/webhook =="
  curl -s -o /dev/null -w '%{http_code}\n' -X POST "$BASE/webhook" -H "X-Hub-Signature-256: sha256=$SIG" -d "$B"
fi

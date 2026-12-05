#!/usr/bin/env bash
# Milestone 2 tests without WhatsApp. Needs the server running (make run) and .env filled in.
# Set WA_DRY_RUN=1 in .env to avoid actually sending replies.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a
BASE=${BASE:-http://127.0.0.1:8000}
ID="wamid.TEST$(date +%s)"
body() { printf '{"entry":[{"changes":[{"value":{"messages":[{"id":"%s","from":"%s","type":"text","text":{"body":"hello bot"}}]}}]}]}' "$ID" "$1"; }
sig() { printf '%s' "$1" | openssl dgst -sha256 -hmac "$WA_APP_SECRET" | sed 's/^.* //'; }
code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }

echo "1. verify challenge (expect 200 + 1234):"
curl -s "$BASE/webhook?hub.mode=subscribe&hub.verify_token=$WA_VERIFY_TOKEN&hub.challenge=1234"; echo
echo "2. wrong verify token (expect 403):"
code "$BASE/webhook?hub.mode=subscribe&hub.verify_token=nope&hub.challenge=1"; echo
B=$(body "$WA_ALLOWED_NUMBER")
echo "3. bad signature (expect 403, no reply):"
code -X POST "$BASE/webhook" -H "X-Hub-Signature-256: sha256=deadbeef" -d "$B"; echo
echo "4. good signature, my number (expect 200 + echo reply):"
code -X POST "$BASE/webhook" -H "X-Hub-Signature-256: sha256=$(sig "$B")" -d "$B"; echo
echo "5. same message id again (expect 200, NO second reply):"
code -X POST "$BASE/webhook" -H "X-Hub-Signature-256: sha256=$(sig "$B")" -d "$B"; echo
ID="wamid.TEST$(date +%s)b"; B=$(body 19995550000)
echo "6. other number, valid signature (expect 200, NO reply):"
code -X POST "$BASE/webhook" -H "X-Hub-Signature-256: sha256=$(sig "$B")" -d "$B"; echo

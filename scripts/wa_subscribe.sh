#!/usr/bin/env bash
# Usage: scripts/wa_subscribe.sh <WABA_ID>   (WhatsApp Business Account ID, from Meta's API Setup page)
# Shows which apps the WABA delivers webhooks to, then subscribes this app. Token is read from .env, never printed.
set -euo pipefail
cd "$(dirname "$0")/.."
WABA="${1:?usage: $0 <WABA_ID>}"
set -a; source .env; set +a
URL="https://graph.facebook.com/v25.0/$WABA/subscribed_apps"
auth() { printf 'header = "Authorization: Bearer %s"\n' "$WA_ACCESS_TOKEN"; }
echo "Current subscriptions:"; auth | curl -sK - "$URL"; echo
echo "Subscribing this app:";  auth | curl -sK - -X POST "$URL"; echo
echo "After:";                 auth | curl -sK - "$URL"; echo

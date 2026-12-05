#!/usr/bin/env bash
# Milestone 4 without WhatsApp: classify sample phrasings with the real local model,
# or run any message through the full router:  scripts/m4_check.sh "your message"
cd "$(dirname "$0")/.."
if [[ $# -gt 0 ]]; then .venv/bin/python -c "import sys; from app import router; print(router.handle(sys.argv[1]))" "$1"; exit; fi
.venv/bin/python - <<'PY'
from app import intent
for t in ["hello", "thanks!", "what's new in my email?", "find the email from Amazon about my order",
          "give me a summary of my last 5 emails", "any LinkedIn messages or recruiter emails this week?",
          "do I have anything I need to reply to?", "what's the weather", "any recruiter emails in the last 3 days", "tell me a bedtime story", "show my last email", "my last 3 emails", "write a python script", "any important mail?", "anything urgent?", "what needs a reply?"]:
    print(f"{t!r:62} -> {intent.classify(t)}")
PY

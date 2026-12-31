#!/usr/bin/env bash
# Usage: request_code.sh <email>
# Setup step 1: asks ScrapingRabbit to email a 6-digit code to the address the user gave. No API key needed.
# Run it only after the user agreed to sign up. Prints the JSON answer (it holds no secret).
set -euo pipefail
email="${1:-}"
if [ -z "$email" ]; then
  echo "Usage: request_code.sh <email>" >&2
  exit 2
fi
# JSON-escape a value we did not choose.
json_escape() { printf '%s' "$1" | tr '\000-\037' ' ' | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g'; }
# The body goes to curl on stdin, so the address does not show in the process list. -q ignores ~/.curlrc.
printf '{"email":"%s"}' "$(json_escape "$email")" | curl -q -sS --proto '=https' --max-time 30 -X POST "https://api.scrapingrabbit.com/v1/signup" \
  -H "Content-Type: application/json" -H "User-Agent: scrapingrabbit-skill/1.1" --data-binary @-
echo

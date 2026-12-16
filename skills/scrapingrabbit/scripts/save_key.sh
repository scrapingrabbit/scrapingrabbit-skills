#!/usr/bin/env bash
# Setup step 2: gets the API key and saves it to ~/.config/scrapingrabbit/api_key (mode 600) without printing it.
#   save_key.sh <email> <6-digit-code> [--name "<name>"]   exchanges the emailed code for a key (creates the account if new)
#   printf '%s' "<key>" | save_key.sh                       saves a key the user created on the dashboard (stdin, not an argument)
# The key is checked with the free /account/credits call before it is saved; the balance is printed, never the key.
set -euo pipefail
api="https://api.scrapingrabbit.com/v1"
key_file="$HOME/.config/scrapingrabbit/api_key"
name=""
args=()
while [ "$#" -gt 0 ]; do
  case "$1" in
    --name) name="${2:-}"; shift ;;
    --name=*) name="${1#--name=}" ;;
    *) args+=("$1") ;;
  esac
  shift
done
json_escape() { printf '%s' "$1" | tr '\000-\037' ' ' | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g'; }

if [ "${#args[@]}" -ge 2 ]; then
  body="$(printf '{"email":"%s","otp":"%s"' "$(json_escape "${args[0]}")" "$(json_escape "${args[1]}")")"
  [ -n "$name" ] && body="$body,\"name\":\"$(json_escape "$name")\""
  response="$(curl -sS --max-time 30 -X POST "$api/signup/verify" -H "Content-Type: application/json" -H "User-Agent: scrapingrabbit-skill/1.1" --data "$body}")"
  key="$(printf '%s' "$response" | sed -n 's/.*"api_key" *: *"\(sr_live_[A-Za-z0-9_-]*\)".*/\1/p')"
  if [ -z "$key" ]; then
    # No key in it, so the answer is safe to show: it is the server's error message.
    echo "Could not verify the code. Server answer: $response" >&2
    exit 1
  fi
else
  key=""
  [ -t 0 ] || key="$(tr -d '[:space:]')"
  case "$key" in
    sr_live_*) ;;
    *) echo "Expected <email> <code>, or a key starting with sr_live_ on standard input." >&2; exit 2 ;;
  esac
fi

# Check the key before saving it. The key goes to curl on stdin, never on the command line.
balance="$(printf 'x-api-key: %s\n' "$key" | curl -sS --max-time 30 -H @- -H "User-Agent: scrapingrabbit-skill/1.1" "$api/account/credits")"
case "$balance" in
  *'"success":true'*) ;;
  *) echo "The key was not accepted, nothing was saved. Server answer: $balance" >&2; exit 1 ;;
esac

mkdir -p "$(dirname "$key_file")"
chmod 700 "$(dirname "$key_file")"
(umask 077 && printf '%s\n' "$key" > "$key_file")
chmod 600 "$key_file"
echo "Saved the API key to $key_file (readable only by you)."
echo "$balance"

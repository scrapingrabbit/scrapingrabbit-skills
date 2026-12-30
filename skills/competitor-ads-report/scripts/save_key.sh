#!/usr/bin/env bash
# Setup step 2: gets the API key and saves it to ~/.config/scrapingrabbit/api_key (mode 600) without printing it.
#   save_key.sh <email> <6-digit-code> [--name "<name>"]   exchanges the emailed code for a key (creates the account if new)
#   printf '%s' "<key>" | save_key.sh                       saves a key the user created on the dashboard (stdin, not an argument)
# The key only ever goes to the fixed host below. curl gets secrets on stdin, never as arguments; -q (it must be first)
# ignores ~/.curlrc, which could otherwise send them elsewhere; redirects are not followed; --proto allows only HTTPS.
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
  response="$(printf '%s}' "$body" | curl -q -sS --proto '=https' --max-time 30 -X POST "$api/signup/verify" -H "Content-Type: application/json" -H "User-Agent: scrapingrabbit-skill/1.1" --data-binary @-)"
  key="$(printf '%s' "$response" | sed -n 's/.*"api_key" *: *"\(sr_live_[A-Za-z0-9_-]*\)".*/\1/p')"
  if [ -z "$key" ]; then
    case "$response" in
      # A key this script cannot read: do not print it.
      *api_key*) echo "The server sent a key in a format this script does not know. Update the skill, or create a key at https://scrapingrabbit.com/dashboard/keys." >&2 ;;
      *) echo "Could not verify the code. Server answer: $response" >&2 ;;
    esac
    exit 1
  fi
else
  key=""
  [ -t 0 ] || key="$(tr -d '[:space:]')"
  case "$key" in
    *[!A-Za-z0-9_-]*) echo "That key has characters a ScrapingRabbit key never has. Copy it again." >&2; exit 2 ;;
    sr_live_*) ;;
    *) echo "Expected <email> <code>, or a key starting with sr_live_ on standard input." >&2; exit 2 ;;
  esac
fi

# Check the key before saving it. The key goes to curl on stdin, never on the command line.
balance="$(printf 'x-api-key: %s\n' "$key" | curl -q -sS --proto '=https' --max-time 30 -H @- -H "User-Agent: scrapingrabbit-skill/1.1" "$api/account/credits")"
case "$balance" in
  *'"success":true'*) ;;
  *) echo "The key was not accepted, nothing was saved. Server answer: $balance" >&2; exit 1 ;;
esac

mkdir -p "$(dirname "$key_file")"
chmod 700 "$(dirname "$key_file")"
# mktemp makes the file mode 600; moving it into place means the key is never in a file others can read.
new_file="$(mktemp "$key_file.XXXXXX")"
printf '%s\n' "$key" > "$new_file"
mv -f "$new_file" "$key_file"
echo "Saved the API key to $key_file (readable only by you)."
echo "$balance"

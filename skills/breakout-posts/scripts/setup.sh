#!/usr/bin/env bash
# Usage: bash setup.sh
# The user runs this in their own terminal. It takes an API key they have, or creates a free ScrapingRabbit account with
# a code sent by email, and saves the key to ~/.config/scrapingrabbit/api_key (mode 600), where call.sh reads it.
# The email address, the code and the key are typed here, so they never pass through a chat with an assistant.
# They go only to the fixed host below, to curl on stdin and never as arguments; -q (it must be first) ignores
# ~/.curlrc, which could otherwise send them elsewhere; redirects are not followed; --proto allows only HTTPS.
set -euo pipefail
api="https://api.scrapingrabbit.com/v1"
keys_page="https://scrapingrabbit.com/dashboard/keys"
key_file="$HOME/.config/scrapingrabbit/api_key"
new_file=""

if ! [ -t 0 ] || ! (: < /dev/tty) 2>/dev/null; then
  echo "setup.sh only works in the user's own terminal; where there is none, create a key at $keys_page and set SCRAPINGRABBIT_API_KEY." >&2
  exit 2
fi

say() { printf '%s\n' "$*" > /dev/tty; }
stop() { say "$1 Nothing was saved."; exit 1; }
clean_up() {
  stty "$terminal" < /dev/tty  # Ctrl-C at the hidden question would leave the echo off
  [ -z "$new_file" ] || rm -f "$new_file"
}
terminal="$(stty -g < /dev/tty)"
trap clean_up EXIT
trap 'say ""; say "Stopped. Nothing was saved."; exit 130' INT TERM HUP

# ask <question> [-s]: puts what the user types into $answer. -s hides it.
ask() {
  printf '%s' "$1" > /dev/tty
  IFS= read -r ${2:+"$2"} answer < /dev/tty || { say ""; stop "No answer."; }
  [ -z "${2:-}" ] || say ""
}
# Bytes, not characters: tr and sed stop at text that is not valid in the user's language setting.
json_escape() { printf '%s' "$1" | LC_ALL=C tr '\000-\037' ' ' | LC_ALL=C sed -e 's/\\/\\\\/g' -e 's/"/\\"/g'; }
request() { curl -q -sS --proto '=https' --max-time 30 -H "User-Agent: scrapingrabbit-skill/1.1" "$@" || stop "Could not reach api.scrapingrabbit.com. Try again later."; }
post() { request -X POST "$api/$1" -H "Content-Type: application/json" --data-binary @-; }
server_message() {
  local text
  text="$(printf '%s' "$1" | LC_ALL=C sed -nE 's/.*"message" *: *"(([^"\\]|\\.)*)".*/\1/p' | LC_ALL=C sed -E 's/\\(.)/\1/g')"
  printf '%s' "${text:-The server gave an unexpected answer.}"
}

send_code() {
  local response
  response="$(printf '{"email":"%s"}' "$(json_escape "$email")" | post signup)"
  case "$response" in
    *'"success":true'*) say "A code is on its way. Look in the spam folder too. It is valid for 10 minutes." ;;
    *) stop "$(server_message "$response")" ;;
  esac
}

# Sets $key to the key of a new account, or a new key of the account the address already has.
sign_up() {
  local response code tries=0 renewed=no
  say "ScrapingRabbit emails a 6-digit code to the address you type here. If the address has no account yet, the code creates one."
  ask "Email address: "
  email="$answer"
  [ -n "$email" ] || stop "No email address."
  send_code
  while [ -z "$key" ]; do
    ask "6-digit code: "
    code="${answer//[[:space:]]/}"
    case "$code" in
      [0-9][0-9][0-9][0-9][0-9][0-9]) response="$(printf '{"email":"%s","otp":"%s"}' "$(json_escape "$email")" "$code" | post signup/verify)" ;;
      *) response='"INVALID_CODE"' ;;
    esac
    key="$(printf '%s' "$response" | sed -n 's/.*"api_key" *: *"\(sr_live_[A-Za-z0-9_-]*\)".*/\1/p')"
    case "$response" in
      *'"credits_held":true'*) say "$(server_message "$response")" ;;
      *'"api_key"'*) [ -n "$key" ] || stop "The server sent a key in a format this script does not know. Update the skill, or create a key at $keys_page." ;;
      *'"INVALID_CODE"'*)
        tries=$((tries + 1))
        [ "$tries" -lt 3 ] || stop "Three wrong codes. Run this again to get a new one."
        say "That code is not right." ;;
      *'"TOO_MANY_ATTEMPTS"'*) stop "Too many wrong codes. Run this again to get a new one." ;;
      *'"CODE_EXPIRED"'*)
        [ "$renewed" = no ] || stop "This code has expired too. Run this again to get a new one."
        ask "The code has expired. Press Enter to get a new one, or Ctrl-C to stop. "
        renewed=yes tries=0
        send_code ;;
      *) stop "$(server_message "$response")" ;;
    esac
  done
}

ask "Paste your API key, or press Enter to create a free account (what you paste stays hidden): " -s
key="${answer//[[:space:]]/}"
case "$key" in
  "") sign_up ;;
  *[!A-Za-z0-9_-]*) stop "That is not a ScrapingRabbit key: it has other characters than letters, digits, _ and -." ;;
  sr_live_*) ;;
  *) stop "That is not a ScrapingRabbit key: those start with sr_live_." ;;
esac

# The key is checked with the free balance call before it is saved.
balance="$(printf 'x-api-key: %s\n' "$key" | request -H @- "$api/account/credits")"
case "$balance" in
  *'"success":true'*) ;;
  *) stop "The key was not accepted: $(server_message "$balance")" ;;
esac

trap '' INT TERM HUP  # From here to the end it takes a moment, and Ctrl-C must not leave half a file.
# mktemp makes the file mode 600; moving it into place means the key is never in a file others can read.
{ mkdir -p "$(dirname "$key_file")" && chmod 700 "$(dirname "$key_file")" && new_file="$(mktemp "$key_file.XXXXXX")" &&
  printf '%s\n' "$key" > "$new_file" && mv -f "$new_file" "$key_file"; } || stop "Could not write $key_file."
say "Saved the API key to $key_file (readable only by you)."
say "Balance: $(printf '%s' "$balance" | sed -nE 's/.*"credits" *: *([0-9]+).*/\1/p') credits. You can go back to your assistant."
[ -z "${SCRAPINGRABBIT_API_KEY:-}" ] || say "Note: SCRAPINGRABBIT_API_KEY is set here, and it is used before the saved key."

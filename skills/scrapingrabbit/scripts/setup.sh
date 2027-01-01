#!/usr/bin/env bash
# Usage: bash setup.sh
# The user runs this in their own terminal. It takes an API key they have, or creates a free ScrapingRabbit account with
# a code sent by email, and saves the key to ~/.config/scrapingrabbit/api_key (mode 600), where call.sh reads it.
# The email address, the code and the key are typed here, so they never pass through a chat with an assistant.
# They go only to the fixed host below, to curl on stdin and never as arguments; -q (it must be first) ignores
# ~/.curlrc, which could otherwise send them elsewhere; redirects are not followed; --proto allows only HTTPS.
set -euo pipefail
# The user's shell may export variables of these names, or everything, and then curl would get the new values too. Nor
# may a trace (xtrace) show them.
set +ax
unset -v answer email code key response balance
if [ -z "${HOME:-}" ]; then
  echo "HOME is not set, so there is no place to save the key. Set it and run this again." >&2
  exit 2
fi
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
  stty "$terminal" < /dev/tty 2> /dev/null || true  # Ctrl-C at the hidden question would leave the echo off
  [ -z "$new_file" ] || rm -f "$new_file"
}
terminal="$(stty -g < /dev/tty)"
trap clean_up EXIT
stop_on_signal() { trap 'say ""; say "Stopped. Nothing was saved."; exit 130' INT TERM HUP QUIT; }
stop_on_signal
trap '' TSTP  # Ctrl-Z: coming back with fg would show what is typed at the hidden question

# ask <question> [-s]: puts what the user types into $answer. -s hides it.
ask() {
  printf '%s' "$1" > /dev/tty
  IFS= read -r ${2:+"$2"} answer < /dev/tty || { say ""; stop "No answer."; }
  [ -z "${2:-}" ] || say ""
}
# Bytes, not characters: tr and sed stop at text that is not valid in the user's language setting.
json_escape() { printf '%s' "$1" | LC_ALL=C tr '\000-\037' ' ' | LC_ALL=C sed -e 's/\\/\\\\/g' -e 's/"/\\"/g'; }
request() { curl -q -sS --proto '=https' --max-time 30 -H "User-Agent: scrapingrabbit-skill/1.1" "$@" || stop "Could not reach api.scrapingrabbit.com. Try again later${email:+ with the same address}."; }
post() { request -X POST "$api/$1" -H "Content-Type: application/json" --data-binary @-; }
server_message() {
  local text
  text="$(printf '%s' "$1" | LC_ALL=C sed -nE 's/.*"message" *: *"(([^"\\]|\\.)*)".*/\1/p' | LC_ALL=C sed -E 's/\\(.)/\1/g' | LC_ALL=C tr '\000-\037\177' ' ')"
  printf '%s' "${text:-The server gave an unexpected answer.}"
}

# Makes the file the key goes into, before a code is sent: a new key is shown only once and must not be lost.
# mktemp gives it mode 600; moving it into place at the end means the key is never in a file others can read.
prepare_file() {
  [ ! -d "$key_file" ] || stop "$key_file is a folder. Remove it and run this again."
  trap '' INT TERM HUP QUIT  # so that $new_file is always known to clean_up
  { mkdir -p "$(dirname "$key_file")" && chmod 700 "$(dirname "$key_file")" && new_file="$(mktemp "$key_file.XXXXXX")"; } || stop "Could not write to $(dirname "$key_file")."
  stop_on_signal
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
    key="$(printf '%s' "$response" | LC_ALL=C sed -n 's/.*"api_key" *: *"\(sr_live_[A-Za-z0-9_-]*\)".*/\1/p')"
    case "$response" in
      *'"api_key"'* | *'"credits_held":true'*)
        [ -n "$key" ] || stop "The server sent no key this script can read. Update the skill, or create a key at $keys_page."
        case "$response" in *'"credits_held":true'*) say "$(server_message "$response")" ;; esac ;;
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
  "") ;;
  *[!A-Za-z0-9_-]*) stop "That is not a ScrapingRabbit key: it has other characters than letters, digits, _ and -." ;;
  sr_live_*) ;;
  *) stop "That is not a ScrapingRabbit key: those start with sr_live_." ;;
esac
prepare_file
[ -n "$key" ] || sign_up

# The key is checked with the free balance call before it is saved.
balance="$(printf 'x-api-key: %s\n' "$key" | request -H @- "$api/account/credits")"
case "$balance" in
  *'"success":true'*) ;;
  *) stop "The key was not accepted: $(server_message "$balance")${email:+ Run this again with the same address to get another key.}" ;;
esac

trap '' INT TERM HUP QUIT  # From here to the end it takes a moment, and Ctrl-C must not leave half a file.
{ printf '%s\n' "$key" > "$new_file" && mv -f "$new_file" "$key_file"; } || stop "Could not write $key_file."
say "Saved the API key to $key_file (readable only by you)."
say "Balance: $(printf '%s' "$balance" | LC_ALL=C sed -nE 's/.*"credits" *: *([0-9]+).*/\1/p') credits. You can go back to your assistant."
[ -z "${SCRAPINGRABBIT_API_KEY:-}" ] || say "Note: SCRAPINGRABBIT_API_KEY is set here, and it is used before the saved key."

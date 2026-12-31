#!/usr/bin/env bash
# Usage: call.sh /youtube/transcript url='https://www.youtube.com/watch?v=dQw4w9WgXcQ'
# One GET to the ScrapingRabbit API. Only paths listed in endpoints.txt are allowed. Prints the JSON answer.
set -euo pipefail
path="${1:-}"
shift || true
here="$(cd "$(dirname "$0")" && pwd)"

# The key: the SCRAPINGRABBIT_API_KEY variable first, then the file setup.sh writes.
key="${SCRAPINGRABBIT_API_KEY:-}"
key_file="$HOME/.config/scrapingrabbit/api_key"
if [ -z "$key" ] && [ -r "$key_file" ]; then
  key="$(tr -d '[:space:]' < "$key_file")"
fi
if [ -z "$key" ]; then
  echo "No API key yet. The user sets one up by running this in their own terminal (never ask for an email address, a code or a key in the chat):" >&2
  printf '  bash %q\n' "$here/setup.sh" >&2
  exit 2
fi
# The key becomes a header line, so anything but these characters (a line break, for example) could add headers.
case "$key" in *[!A-Za-z0-9_-]*) echo "The API key has characters a ScrapingRabbit key never has. Check SCRAPINGRABBIT_API_KEY or $key_file." >&2; exit 2 ;; esac
# The character check comes first: grep reads a line break in $path as a second pattern, which would pass the list.
case "$path" in *[!a-z0-9/_-]*) known=no ;; *) grep -qxF -- "$path" "$here/endpoints.txt" && known=yes || known=no ;; esac
if [ "$known" = no ]; then
  echo "Unknown endpoint '$path'. Allowed endpoints are listed in $here/endpoints.txt" >&2
  exit 2
fi

args=()
for pair in "$@"; do
  case "$pair" in
    *=*) args+=(--data-urlencode "$pair") ;;
    *) echo "Parameters must look like name=value, got '$pair'" >&2; exit 2 ;;
  esac
done

# The key goes to curl on stdin as a header file, so it never appears in the process list or in this script's output.
# -q (it must be first) ignores ~/.curlrc, which could otherwise add another URL and send it the key. Redirects are
# not followed (no -L), and --proto refuses anything but HTTPS.
printf 'x-api-key: %s\n' "$key" | curl -q -sS --proto '=https' --fail-with-body -G --max-time 90 -H @- ${args[@]+"${args[@]}"} "https://api.scrapingrabbit.com/v1${path}"
echo

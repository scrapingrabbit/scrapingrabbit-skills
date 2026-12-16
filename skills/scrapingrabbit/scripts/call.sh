#!/usr/bin/env bash
# Usage: call.sh /youtube/transcript url=https://www.youtube.com/watch?v=dQw4w9WgXcQ
# One GET to the ScrapingRabbit API. Only paths listed in endpoints.txt are allowed. Prints the JSON answer.
set -euo pipefail
path="${1:-}"
shift || true
here="$(cd "$(dirname "$0")" && pwd)"

# The key: the SCRAPINGRABBIT_API_KEY variable first, then the file save_key.sh writes.
key_file="$HOME/.config/scrapingrabbit/api_key"
if [ -z "${SCRAPINGRABBIT_API_KEY:-}" ] && [ -r "$key_file" ]; then
  SCRAPINGRABBIT_API_KEY="$(tr -d '[:space:]' < "$key_file")"
fi
if [ -z "${SCRAPINGRABBIT_API_KEY:-}" ]; then
  echo "No API key yet. Follow 'Setup' in SKILL.md: scripts/request_code.sh <email>, then scripts/save_key.sh <email> <code>." >&2
  exit 2
fi
if ! grep -qxF -- "$path" "$here/endpoints.txt"; then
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
printf 'x-api-key: %s\n' "$SCRAPINGRABBIT_API_KEY" | curl -sS --fail-with-body -G --max-time 90 -H @- ${args[@]+"${args[@]}"} "https://api.scrapingrabbit.com/v1${path}"
echo

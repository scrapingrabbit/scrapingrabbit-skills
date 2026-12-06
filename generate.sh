#!/usr/bin/env bash
# Run: ./generate.sh
# Rebuilds the endpoint allowlist and the endpoint table in the skill from the live OpenAPI file (one source of truth).
# SCRAPINGRABBIT_SPEC (a file path or URL) reads another copy, for example a local build of the spec.
set -euo pipefail
source="${SCRAPINGRABBIT_SPEC:-https://scrapingrabbit.com/openapi.json}"
case "$source" in http://*|https://*) ;; *) source="$(cd "$(dirname "$source")" && pwd)/$(basename "$source")" ;; esac
cd "$(dirname "$0")/skills/scrapingrabbit"
spec="$(mktemp)"
case "$source" in
  http://*|https://*) curl -fsS "$source" -o "$spec" ;;
  *) cp "$source" "$spec" ;;
esac
jq -r '.paths | to_entries[] | select(.value.get) | .key' "$spec" | sort > scripts/endpoints.txt
# An x-one-of group (none of its params is required, but the API needs one) is shown as one entry, so the reader knows
# to send one of them; every other param is listed as required or optional.
jq -r '.paths | to_entries | sort_by(.key)[] | select(.value.get) | .value.get as $g | ($g["x-one-of"] // null) as $one
  | "| `\(.key)` | \($g.summary) | " + (
      (if $one then [($one.names | map("`\(.)`") | join(" or ")) + (if $one.exactly then " (send exactly one)" else " (send at least one)" end)] else [] end)
      + [$g.parameters[]? | select(.in=="query") | .name as $n | select($one == null or ($one.names | index($n)) == null)
          | (if .required then "`\(.name)`" else "`\(.name)` (optional)" end)]
      | join(", ")) + " | \($g["x-credits"] // 0) |"' "$spec" > endpoints-table.md
rm -f "$spec"
# Build SKILL.md from the template with the table filled in.
sed -e '/{{ENDPOINTS_TABLE}}/{r endpoints-table.md' -e 'd' -e '}' ../../SKILL.template.md > SKILL.md
rm -f endpoints-table.md
echo "wrote $(wc -l < scripts/endpoints.txt | tr -d ' ') endpoints"

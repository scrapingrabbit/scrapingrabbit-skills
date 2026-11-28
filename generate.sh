#!/usr/bin/env bash
# Run: ./generate.sh
# Rebuilds the endpoint allowlist and the endpoint table in the skill from the live OpenAPI file (one source of truth).
set -euo pipefail
cd "$(dirname "$0")/skills/scrapingrabbit"
spec="$(mktemp)"
curl -fsS https://scrapingrabbit.com/openapi.json -o "$spec"
jq -r '.paths | to_entries[] | select(.value.get) | .key' "$spec" | sort > scripts/endpoints.txt
jq -r '.paths | to_entries | sort_by(.key)[] | select(.value.get) | .value.get as $g
  | "| `\(.key)` | \($g.summary) | " + ([$g.parameters[]? | select(.in=="query") | (if .required then "`\(.name)`" else "`\(.name)` (optional)" end)] | join(", ")) + " | \($g["x-credits"] // 0) |"' "$spec" > endpoints-table.md
rm -f "$spec"
# Build SKILL.md from the template with the table filled in.
sed -e '/{{ENDPOINTS_TABLE}}/{r endpoints-table.md' -e 'd' -e '}' ../../SKILL.template.md > SKILL.md
rm -f endpoints-table.md
echo "wrote $(wc -l < scripts/endpoints.txt | tr -d ' ') endpoints"

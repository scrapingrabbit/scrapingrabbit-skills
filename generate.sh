#!/usr/bin/env bash
# Run: ./generate.sh                       reads the live OpenAPI file
#      ./generate.sh path/to/openapi.json  reads a local copy (SCRAPINGRABBIT_SPEC=<path or URL> does the same)
# Rebuilds everything under skills/ except the scripts of the scrapingrabbit skill, which are the source of all copies:
#   skills/scrapingrabbit   endpoint list and table, from SKILL.template.md
#   skills/<workflow>       SKILL.md from workflows/<workflow>.md, with copies of the scripts, the Setup section of
#                           SKILL.template.md as references/setup.md, and an endpoint list of only the calls it makes
#   tests/spec.json         the parts of the OpenAPI file that the tests check the skills against
set -euo pipefail
source="${1:-${SCRAPINGRABBIT_SPEC:-https://scrapingrabbit.com/openapi.json}}"
root="$(cd "$(dirname "$0")" && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
spec="$work/openapi.json"
case "$source" in
  http://*|https://*) curl -fsS "$source" -o "$spec" ;;
  *) cp "$source" "$spec" ;;
esac

main="$root/skills/scrapingrabbit"
jq -r '.paths | to_entries[] | select(.value.get) | .key' "$spec" | LC_ALL=C sort > "$main/scripts/endpoints.txt"
# An x-one-of group (none of its params is required, but the API needs one) is shown as one entry, so the reader knows
# to send one of them; every other param is listed as required or optional.
jq -r '.paths | to_entries | sort_by(.key)[] | select(.value.get) | .value.get as $g | ($g["x-one-of"] // null) as $one
  | "| `\(.key)` | \($g.summary) | " + (
      (if $one then [($one.names | map("`\(.)`") | join(" or ")) + (if $one.exactly then " (send exactly one)" else " (send at least one)" end)] else [] end)
      + [$g.parameters[]? | select(.in=="query") | .name as $n | select($one == null or ($one.names | index($n)) == null)
          | (if .required then "`\(.name)`" else "`\(.name)` (optional)" end)]
      | join(", ")) + " | \($g["x-credits"] // 0) |"' "$spec" > "$work/table.md"

# fill <template> <placeholder> <file>: the template with the line {{placeholder}} replaced by the file.
fill() { sed -e "/^{{$2}}\$/{r $3" -e 'd' -e '}' "$1"; }
fill "$root/SKILL.template.md" ENDPOINTS_TABLE "$work/table.md" > "$main/SKILL.md"
echo "scrapingrabbit: $(wc -l < "$main/scripts/endpoints.txt" | tr -d ' ') endpoints"

for template in "$root"/workflows/[a-z]*.md; do
  name="$(basename "$template" .md)"
  skill="$root/skills/$name"
  mkdir -p "$skill/scripts" "$skill/references"
  fill "$template" SETUP "$root/workflows/_setup.md" > "$work/half.md"
  fill "$work/half.md" RULES "$root/workflows/_rules.md" > "$skill/SKILL.md"
  rm -f "$skill"/scripts/*.sh  # also the copy of a script that is gone from the source
  cp -p "$main"/scripts/*.sh "$skill/scripts/"
  sed -n '/^## Setup$/,/^## Make a call$/p' "$root/SKILL.template.md" | sed -e '$d' > "$skill/references/setup.md"
  grep -oE 'call\.sh /[a-z0-9/_-]+' "$skill/SKILL.md" | cut -d' ' -f2 | LC_ALL=C sort -u > "$skill/scripts/endpoints.txt"
  unknown="$(LC_ALL=C comm -23 "$skill/scripts/endpoints.txt" "$main/scripts/endpoints.txt")"
  if [ -n "$unknown" ]; then echo "$name calls paths the API does not have: $unknown" >&2; exit 1; fi
  echo "$name: $(wc -l < "$skill/scripts/endpoints.txt" | tr -d ' ') endpoints"
done

# One line per endpoint, so a price or parameter change is easy to read in a diff. Answer fields come from the example
# answers and are kept only for the endpoints the workflows call.
cat "$root"/skills/*/scripts/endpoints.txt | sort | uniq -d | jq -R . | jq -s . > "$work/used.json"
jq -r --slurpfile used "$work/used.json" '
  [.paths | to_entries | sort_by(.key)[] | select(.value.get) | .key as $path | .value.get as $g | {
    credits: ($g["x-credits"] // 0),
    one_of: ($g["x-one-of"].names // []),
    params: ([$g.parameters[]? | select(.in == "query") | {key: .name, value: ({required: (.required // false)} + (.schema | {enum, minimum, maximum, maxLength, pattern} | with_entries(select(.value != null))))}] | from_entries)
  } + (if $used[0] | index($path) then {fields: ([$g.responses["200"].content["application/json"].example | paths
      | map(if type == "number" then "[]" else tostring end) | join(".") | gsub("\\.\\[\\]"; "[]")] | unique),
      # Fields an example does not show, such as one that is only there sometimes, are named in the description.
      described: ([$g.description // "" | scan("\\b[a-z]+(?:_[a-z]+)+\\b")] | unique)} else {} end)
  | "\($path | tojson): \(tojson)"] | "{\n" + join(",\n") + "\n}"' "$spec" > "$root/tests/spec.json"

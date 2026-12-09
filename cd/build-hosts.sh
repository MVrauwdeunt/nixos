#!/usr/bin/env bash
set -euo pipefail

plan=$1
state=$2

# Validate the initial build plan.
jq -e '
  .schema == 1 and
  (.revision | test("^[0-9a-f]{40}$")) and
  (.candidate | type == "object" and length > 0) and
  .plan.blocked == false and
  .plan.reuse_candidates == [] and
  .plan.build == (.candidate | keys)
' "$plan" >/dev/null

revision=$(jq -er '.revision' "$plan")
hosts=$(jq -er '.plan.build[]' "$plan")

release="$state/builds/$revision"

mkdir -p "$release/closures"

# Invalidate the previous result before retrying.
rm -f "$release/result.json"

work=$(mktemp -d "$release/.build.XXXXXX")
trap 'rm -rf -- "$work"' EXIT

results='{}'

while IFS= read -r host; do
  echo
  echo "========== Building $host =========="

  [[ "$host" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]]

  # Prevent starting another build on a nearly full store.
  available=$(df -B1 --output=avail /nix/store | tail -n1)

  if (( available < 20 * 1024**3 )); then
    echo "ERROR: Insufficient free disk space" >&2
    exit 1
  fi

  drv=$(jq -er --arg host "$host" \
    '.candidate[$host]' "$plan")

  [[ "$drv" =~ ^/nix/store/[0123456789abcdfghijklmnpqrsvwxyz]{32}-[^/[:space:]]+\.drv$ ]]

  expected=$(nix-store -q --outputs "$drv")

  [[ "$expected" =~ ^/nix/store/[0123456789abcdfghijklmnpqrsvwxyz]{32}-[^/[:space:]]+$ ]]

  # Build the exact planned derivation.
  time nix build \
    --max-jobs 2 \
    --cores 2 \
    --print-build-logs \
    --out-link "$release/closures/$host" \
    "$drv^out"

  actual=$(readlink -e "$release/closures/$host")

  if [[ "$actual" != "$expected" ]]; then
    echo "ERROR: Unexpected closure for $host" >&2
    exit 1
  fi

  nix path-info -Sh "$actual"

  results=$(jq \
    --arg host "$host" \
    --arg drv "$drv" \
    --arg closure "$actual" \
    '. + {
      ($host): {
        derivation: $drv,
        closure: $closure
      }
    }' <<< "$results")

  echo "PASS: $host"

done <<< "$hosts"

# Publish only after every requested build succeeds.
jq -n \
  --arg revision "$revision" \
  --arg timestamp "$(date -u +%FT%TZ)" \
  --argjson systems "$results" \
  '{
    schema: 1,
    revision: $revision,
    timestamp: $timestamp,
    status: "built",
    systems: $systems
  }' > "$work/result.json"

mv -T "$work/result.json" "$release/result.json"

jq . "$release/result.json"

echo "PASS: All planned systems built successfully"

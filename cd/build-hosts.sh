#!/usr/bin/env bash
set -euo pipefail

plan=$1
state=$2

# Validate the incremental build plan.
jq -e '
  .schema == 1 and
  (.revision | test("^[0-9a-f]{40}$")) and
  (.candidate | type == "object" and length > 0) and
  .plan.blocked == false and
  .plan.removed == [] and
  (.baseline | test("^[0-9a-f]{40}$")) and
  (.plan.build | type == "array") and
  (.plan.reuse_candidates | type == "array") and
  ((.plan.build + .plan.reuse_candidates | sort) == (.candidate | keys))
' "$plan" >/dev/null

revision=$(jq -er '.revision' "$plan")
hosts=$(jq -er '.candidate | keys[]' "$plan")

release="$state/builds/$revision"

mkdir -p "$release/closures"

# Keep the last successful manifest until its replacement is complete.
# The service invalidates the publisher handoff before each build.

work=$(mktemp -d "$release/.build.XXXXXX")
trap 'rm -rf -- "$work"' EXIT

results='{}'

while IFS= read -r host; do
  echo
  echo "========== Processing $host =========="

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

  # Reuse an existing local output and register a new GC root.
  if jq -e --arg host "$host" \
      '.plan.reuse_candidates | index($host) != null' "$plan" >/dev/null &&
      nix path-info "$expected" >/dev/null 2>&1; then

    echo "REUSE: $host"

    nix-store --realise "$expected" \
      --option substitute false \
      --add-root "$release/closures/$host"

  else
    # Fall back to realising the exact derivation if reuse is unavailable.
    if jq -e --arg host "$host" \
        '.plan.reuse_candidates | index($host) != null' "$plan" >/dev/null; then
      echo "REUSE MISS: $host; realising the planned derivation"
    fi

    echo "BUILD: $host"

    time nix build \
      --max-jobs 2 \
      --cores 2 \
      --print-build-logs \
      --out-link "$release/closures/$host" \
      "$drv^out"
  fi

  # Verify that the realised output matches the planned derivation.
  actual=$(readlink -e "$release/closures/$host")

  if [[ "$actual" != "$expected" ]]; then
    echo "ERROR: Unexpected closure for $host" >&2
    exit 1
  fi

  nix path-info -Sh "$actual"

  # Include both built and reused systems in the release manifest.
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

# Publish only after every requested system is available.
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

#!/usr/bin/env bash
set -euo pipefail

# Called with a detached checkout of the exact fleet revision.
repo=$1
revision=$2
shift 2

[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
[[ "$(git -C "$repo" rev-parse HEAD)" == "$revision" ]]
(( $# > 0 && $# <= 64 ))

state="$STATE_DIRECTORY"
work=$(mktemp -d "$state/.sextant-build.XXXXXX")
trap 'rm -rf -- "$work"' EXIT

exec 3>&1
exec 1>&2

# Reuse the existing builder and persistent GC roots.
candidate='{}'

for host in "$@"; do
  [[ "$host" =~ ^[A-Za-z0-9][A-Za-z0-9_-]*$ ]]

  drv=$(nix eval --no-update-lock-file --raw \
    "$repo#nixosConfigurations.$host.config.system.build.toplevel.drvPath")

  candidate=$(jq -e --arg host "$host" --arg drv "$drv" '
    if has($host)
    then error("duplicate host")
    else . + {($host):$drv}
    end
  ' <<< "$candidate")
done

jq -n \
  --arg revision "$revision" \
  --argjson candidate "$candidate" '{
    schema: 1,
    revision: $revision,
    baseline: $revision,
    candidate: $candidate,
    plan: {
      blocked: false,
      removed: [],
      build: [],
      reuse_candidates: ($candidate | keys)
    }
  }' > "$work/plan.json"

# The existing builder realises missing outputs and verifies derivations.
bash "$ASGARD_BUILD_HOSTS" "$work/plan.json" "$state"

archive=$(nix flake archive --no-update-lock-file --json "$repo")

sources=$(jq -ce '
  [.. | objects | .path? // empty] |
  unique |
  if length > 0
  then .
  else error("no flake sources")
  end
' <<< "$archive")

mkdir -p "$state/builds/$revision/sources"

while IFS= read -r source; do
  [[ "$source" =~ ^/nix/store/[0123456789abcdfghijklmnpqrsvwxyz]{32}-[^/[:space:]]+$ ]]

  nix-store --realise "$source" \
    --option substitute false \
    --add-root "$state/builds/$revision/sources/$(basename "$source")"
done < <(jq -r '.[]' <<< "$sources")

jq --argjson sources "$sources" \
  '. + {sources: $sources}' \
  "$state/builds/$revision/result.json" \
  > "$work/manifest.json"

# The publisher receives data, not commands.
python3 "$ASGARD_PUBLISH_CLIENT" "$work/manifest.json" >&3

#!/usr/bin/env bash
set -euo pipefail

# The connected Unix socket is stdin/stdout.
exec 3>&1
exec 1>&2

umask 077

work=$(mktemp -d "$STATE_DIRECTORY/.sextant-request.XXXXXX")
trap 'rm -rf -- "$work"' EXIT

manifest="$work/manifest.json"

timeout 15s head -c 1048577 > "$manifest"

(( $(wc -c < "$manifest") <= 1048576 ))

revision=$(jq -er '
  .revision | select(test("^[0-9a-f]{40}$"))
' "$manifest")

# Reuse existing signing, upload and verification.
bash "$ASGARD_PUBLISH_CACHE" \
  "$revision" \
  "$ASGARD_CACHE_KNOWN_HOSTS" \
  "$ASGARD_CACHE_PUBLIC_KEY" \
  "$manifest" \
  "$work/published"

# Return success only after remote cache verification.
jq -ce --arg revision "$revision" '
  select(.revision == $revision and .status == "published") |
  {revision, status, systems: (.systems | map_values(.closure))}
' "$work/published/$revision.json" >&3

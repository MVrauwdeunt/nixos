#!/usr/bin/env bash
set -euo pipefail

revision=$1
known_hosts=$2
public_key=$3

manifest="/var/lib/brokkr-cd-handoff/$revision.json"
cache_url="https://nix-cache.fiordland-gar.ts.net"
destination="cache-publisher@100.108.247.120:."

# Validate the explicitly requested revision.
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
test -r "$manifest"

# Validate the build manifest.
jq -e --arg revision "$revision" '
  .schema == 1 and
  .revision == $revision and
  .status == "built" and
  (.systems | type == "object" and length > 0) and
  all(.systems[];
    (.derivation | type == "string") and
    (.closure | type == "string")
  )
' "$manifest" >/dev/null

signing_key="$CREDENTIALS_DIRECTORY/signing-key"
upload_key="$CREDENTIALS_DIRECTORY/upload-key"

# Verify the signing key pair.
[[ "$(nix key convert-secret-to-public < "$signing_key")" \
   == "$(cat "$public_key")" ]]

work=$(mktemp -d "$STATE_DIRECTORY/.publish.XXXXXX")
trap 'rm -rf -- "$work"' EXIT

cache="$work/cache"
mkdir -p "$cache"

# Serialize publishing operations.
exec 9>"$STATE_DIRECTORY/.lock"
flock -n 9 || {
  echo "ERROR: Another publication is active" >&2
  exit 1
}

# Check available staging storage.
available=$(df -B1 --output=avail "$STATE_DIRECTORY" | tail -n1)

if (( available < 20 * 1024**3 )); then
  echo "ERROR: Insufficient staging storage" >&2
  exit 1
fi

closures=()

while IFS=$'\t' read -r host drv closure; do
  [[ "$host" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]]
  [[ "$drv" =~ ^/nix/store/[0123456789abcdfghijklmnpqrsvwxyz]{32}-[^/[:space:]]+\.drv$ ]]
  [[ "$closure" =~ ^/nix/store/[0123456789abcdfghijklmnpqrsvwxyz]{32}-[^/[:space:]]+$ ]]

  expected=$(nix-store -q --outputs "$drv")

  [[ "$expected" == "$closure" ]]

  nix path-info "$closure" >/dev/null

  closures+=("$closure")

  echo "PASS: Validated closure for $host"

done < <(
  jq -r '.systems | to_entries[] |
    [.key, .value.derivation, .value.closure] | @tsv' "$manifest"
)

(( ${#closures[@]} > 0 ))

# Export and sign complete closures.
echo "========== Exporting signed closures =========="

nix copy \
  --from daemon \
  --to "file://$cache?compression=zstd&compression-level=3&secret-key=$signing_key" \
  "${closures[@]}"

# Verify signatures before uploading.
nix store verify \
  --store "file://$cache" \
  --recursive \
  --no-contents \
  --sigs-needed 1 \
  --option trusted-public-keys "$(cat "$public_key")" \
  "${closures[@]}"

# Ensure files can be served by Nginx.
chmod -R a+rX "$cache"

ssh_command="ssh -F /dev/null -p 2222 \
  -i $upload_key \
  -o BatchMode=yes \
  -o IdentitiesOnly=yes \
  -o StrictHostKeyChecking=yes \
  -o GlobalKnownHostsFile=/dev/null \
  -o UserKnownHostsFile=$known_hosts \
  -o ConnectTimeout=10"

upload() {
  rsync -rp \
    --ignore-existing \
    --stats \
    -e "$ssh_command" \
    "$@"
}

# Upload NAR payloads before publishing metadata.
echo "========== Uploading NAR files =========="

upload "$cache/nar/" "$destination/nar/"

echo "========== Publishing cache metadata =========="

upload "$cache/nix-cache-info" "$destination/"

upload \
  --include='/*.narinfo' \
  --exclude='*' \
  "$cache/" "$destination/"

# Verify remote signatures and NAR contents.
echo "========== Verifying remote binary cache =========="

nix store verify \
  --store "$cache_url" \
  --recursive \
  --sigs-needed 1 \
  --option trusted-public-keys "$(cat "$public_key")" \
  --option narinfo-cache-negative-ttl 0 \
  --option narinfo-cache-positive-ttl 0 \
  "${closures[@]}"

# Record successful publication atomically.
mkdir -p "$STATE_DIRECTORY/published"

jq \
  --arg publishedAt "$(date -u +%FT%TZ)" \
  --arg cache "$cache_url" \
  '. + {
    status: "published",
    publishedAt: $publishedAt,
    cache: $cache
  }' "$manifest" > "$work/result.json"

mv -T "$work/result.json" \
  "$STATE_DIRECTORY/published/$revision.json"

echo "PASS: Revision $revision published successfully"

#!/usr/bin/env bash
set -euo pipefail

cache=/var/lib/trivy-ci-cache
expected="${TRIVY_EXPECTED_VERSION:?Expected Trivy version not configured}"

# Refuse to publish databases for an unexpected scanner version.
version=$(trivy --version | sed -n '1p')
[[ "$version" == "$expected" ]] || {
  echo "Unexpected Trivy version: $version" >&2
  exit 1
}

# Keep room for the previous snapshot, staging and downloads.
free=$(df -PB1 "$cache" | awk 'NR == 2 { print $4 }')

if (( free < 12 * 1024 * 1024 * 1024 )); then
  echo "Insufficient free space for Trivy cache refresh" >&2
  exit 1
fi

# The lock file is never replaced.
touch "$cache/snapshot.lock"
chmod 0644 "$cache/snapshot.lock"

stage=$(mktemp -d "$cache/snapshot.XXXXXXXX")
name=$(basename "$stage")

cleanup() {
  if [[ $(readlink "$cache/current" || true) != "$name" ]]; then
    rm -rf -- "$stage"
  fi
}

trap cleanup EXIT

# Seed the private staging area from the previous verified snapshot.
if [[ -f "$cache/current/SHA256SUMS" ]] &&
   [[ $(cat "$cache/current/trivy-version") == "$expected" ]] &&
   (cd "$cache/current" && sha256sum --check --status SHA256SUMS); then
  cp -a --reflink=auto \
    "$cache/current/db" \
    "$cache/current/java-db" \
    "$stage/"
fi

# Check the actual database age, not just the download timestamp.
database_fresh() {
  local directory=$1 schema=$2 filename=$3 margin=$4
  local max_age=$5

  [[ -s "$stage/$directory/$filename" ]] &&
    jq -e --argjson schema "$schema" --argjson margin "$margin" \
      --argjson max_age "$max_age" '
        def epoch: sub("\\.[0-9]+Z$"; "Z") | fromdateiso8601;
        now as $now |
        (.UpdatedAt | epoch) as $updated |
        (.NextUpdate | epoch) as $expires |
        .Version == $schema and
        $updated <= $now and
        $now + $margin < $expires and
        $now + $margin - $updated <= $max_age
      ' "$stage/$directory/metadata.json" >/dev/null
}

for entry in db:2:trivy.db:86400:--download-db-only java-db:1:trivy-java.db:259200:--download-java-db-only; do
  IFS=: read -r directory schema filename max_age option <<< "$entry"

  # Refresh before expiry, even if Trivy would retain its local copy.
  if ! database_fresh "$directory" "$schema" "$filename" 10800 "$max_age"; then
    echo "Refreshing $directory before expiry"
    rm -rf -- "$stage/$directory"
  fi

  trivy image \
    --cache-dir "$stage" \
    --timeout 15m \
    --skip-version-check \
    --no-progress "$option"

  # A registry may still return an old database. Never publish expired data.
  database_fresh "$directory" "$schema" "$filename" 0 "$max_age"
done

# Recheck both databases after all downloads.
database_fresh db 2 trivy.db 0 86400
database_fresh java-db 1 trivy-java.db 0 259200

[[ -s "$stage/db/trivy.db" &&
   -s "$stage/java-db/trivy-java.db" ]]

printf '%s\n' "$version" > "$stage/trivy-version"

(
  cd "$stage"

  sha256sum \
    db/trivy.db \
    db/metadata.json \
    java-db/trivy-java.db \
    java-db/metadata.json \
    trivy-version > SHA256SUMS
)

chmod 0755 "$stage" "$stage/db" "$stage/java-db"

chmod 0644 \
  "$stage/db/"* \
  "$stage/java-db/"* \
  "$stage/trivy-version" \
  "$stage/SHA256SUMS"

# Publish atomically under an exclusive lock.
exec 9<>"$cache/snapshot.lock"
flock -x 9

rm -f -- "$cache/.current.new"

ln -s -- "$name" "$cache/.current.new"

mv -Tf -- "$cache/.current.new" "$cache/current"

# Remove obsolete generations while readers are excluded.
find "$cache" -maxdepth 1 -type d \
  -name 'snapshot.*' \
  ! -name "$name" \
  -exec rm -rf -- {} +

flock -u 9

echo "Published Trivy snapshot: $name"
du -sh "$stage"

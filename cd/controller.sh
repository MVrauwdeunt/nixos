#!/usr/bin/env bash
set -euo pipefail

repository="https://forgejo.fiordland-gar.ts.net/zanbee/nixos.git"
builder_state=/var/lib/brokkr-cd
publisher_state=/var/lib/brokkr-cd-publisher
handoff=/var/lib/brokkr-cd-handoff
failure="$STATE_DIRECTORY/last-failure"
retry_delay=300

# Run data access and Git operations without root privileges.
as_user() (
  local user=$1
  shift

  # Leave the private root-owned working directory.
  cd /

  exec setpriv --reuid="$user" --regid="$user" --clear-groups -- "$@"
)

valid_revision() {
  [[ "$1" =~ ^[0-9a-f]{40}$ ]]
}

is_published() {
  local revision=$1

  as_user cd-publisher jq -e --arg rev "$revision" '
    .schema == 1 and .revision == $rev and
    .status == "published" and
    (.systems | type == "object" and length > 0)
  ' "$publisher_state/published/$revision.json" >/dev/null 2>&1
}

# Serialize controller runs.
exec 9>"$STATE_DIRECTORY/.lock"
flock -n 9 || exit 0

# Resolve the current main revision.
remote=$(as_user cd-builder env \
  HOME="$builder_state" \
  GIT_TERMINAL_PROMPT=0 \
  GIT_CONFIG_GLOBAL=/dev/null \
  GIT_CONFIG_NOSYSTEM=1 \
  timeout 30s git ls-remote --exit-code \
    "$repository" refs/heads/main)

read -r revision ref <<< "$remote"

valid_revision "$revision" && [[ "$ref" == refs/heads/main ]] || {
  echo "ERROR: Invalid main revision" >&2
  exit 1
}

# Skip the currently deployed release.
production=$(as_user cd-builder env \
  HOME="$builder_state" \
  GIT_TERMINAL_PROMPT=0 \
  timeout 30s git ls-remote --exit-code \
    "$repository" refs/heads/production)

read -r production_revision production_ref <<< "$production"

valid_revision "$production_revision"
[[ "$production_ref" == refs/heads/production ]]

if [[ "$revision" == "$production_revision" ]] &&
   is_published "$revision"; then
  echo "SKIP: $revision already in production"
  rm -f "$failure"
  exit 0
fi

# Defer if a manually started CD operation is active.
busy=$(systemctl list-units --type=service \
  --state=activating,active,deactivating \
  --no-legend --plain --no-pager \
  brokkr-cd-plan.service brokkr-cd-build.service \
  'brokkr-cd-publish@*.service')

if [[ -n "$busy" ]]; then
  echo "SKIP: Another CD operation is active"
  exit 0
fi

# Apply a cooldown after a failed attempt.
if [[ -f "$failure" ]]; then
  failed_revision=""
  failed_at=""

  read -r failed_revision failed_at < "$failure" || true

  now=$(date +%s)

  if [[ "$failed_revision" == "$revision" &&
        "$failed_at" =~ ^[0-9]{1,12}$ ]] &&
     (( now >= 10#$failed_at &&
        now - 10#$failed_at < retry_delay )); then

    echo "SKIP: Retry cooldown for $revision"
    exit 0
  fi
fi

attempted=$revision

record_failure() {
  local rc=$?

  if (( rc != 0 )); then
    printf '%s %s\n' \
      "$attempted" "$(date +%s)" > "$failure.tmp"

    mv -T "$failure.tmp" "$failure"

    echo "ERROR: CD failed for $attempted (exit $rc)" >&2
  fi
}

trap record_failure EXIT

# Resume promotion without rebuilding an already published release.
if is_published "$revision"; then
  systemctl start "brokkr-cd-promote@$revision.service"
  rm -f "$failure"
  exit 0
fi

# Start the existing incremental builder.
echo "BUILD: Requested revision $revision"

systemctl start brokkr-cd-build.service

# The builder may have selected a newer main revision.
actual=$(as_user cd-builder jq -er '
  select(.schema == 1 and .plan.blocked == false) | .revision
' "$builder_state/latest-plan.json")

valid_revision "$actual" || exit 1

attempted=$actual

# Confirm a complete handoff for the actual built revision.
as_user cd-publisher jq -e --arg rev "$actual" '
  .schema == 1 and .revision == $rev and .status == "built" and
  (.systems | type == "object" and length > 0)
' "$handoff/$actual.json" >/dev/null

if [[ "$actual" != "$revision" ]]; then
  echo "INFO: Builder selected newer candidate $actual"
fi

# Start publication only after a successful build.
if ! is_published "$actual"; then
  echo "PUBLISH: $actual"

  systemctl start "brokkr-cd-publish@$actual.service"
fi

# Require a successful publication manifest.
if ! is_published "$actual"; then
  echo "ERROR: Published manifest missing or invalid" >&2
  exit 1
fi

systemctl start "brokkr-cd-promote@$actual.service"

rm -f "$failure"

echo "PASS: Release $actual promoted automatically"

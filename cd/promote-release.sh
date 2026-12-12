#!/usr/bin/env bash
set -euo pipefail

fail() {
  echo "ERROR: $*" >&2
  exit 1
}

revision=${1:-}
manifest=${2:-}
mode=${3:---check}

repository="https://forgejo.fiordland-gar.ts.net/zanbee/nixos.git"
cache="https://nix-cache.fiordland-gar.ts.net"

[[ "$revision" =~ ^[0-9a-f]{40}$ ]] ||
  fail "Invalid Git revision"

[[ -f "$manifest" ]] ||
  fail "Publication manifest not found"

[[ "$mode" == "--check" || "$mode" == "--promote" ]] ||
  fail "Invalid execution mode"

repo=$(git rev-parse --show-toplevel)

umask 077
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT

# Snapshot the publication manifest.
cp -- "$manifest" "$work/manifest.json"

cd "$repo"

# Verify that the candidate belongs to main.
git fetch --no-tags origin refs/heads/main
main=$(git rev-parse FETCH_HEAD)

git merge-base --is-ancestor "$revision" "$main" ||
  fail "Candidate is not part of main"

# Prevent non-fast-forward production promotions.
production=$(git ls-remote --heads origin refs/heads/production)

if [[ -n "$production" ]]; then
  git fetch --no-tags origin refs/heads/production
  previous=$(git rev-parse FETCH_HEAD)

  git merge-base --is-ancestor "$previous" "$revision" ||
    fail "Production promotion is not a fast-forward"
else
  previous="none"
fi

# Independently evaluate the exact candidate revision.
flake="git+${repository}?ref=refs/heads/main&rev=$revision"

echo "========== Evaluating release candidate =========="

nix eval \
  --no-update-lock-file \
  --json "$flake#deploy.nodes" \
  --apply builtins.attrNames \
  > "$work/hosts.json"

jq -e '
  type == "array" and
  length > 0 and
  all(.[]; type == "string" and
    test("^[A-Za-z0-9][A-Za-z0-9._-]*$"))
' "$work/hosts.json" >/dev/null

names=$(jq -r '.[] | @json' "$work/hosts.json")

expression="configs: builtins.listToAttrs (
  map (name:
    let
      toplevel = (builtins.getAttr name configs)
        .config.system.build.toplevel;
    in {
      inherit name;
      value = {
        derivation = toplevel.drvPath;
        closure = toplevel.outPath;
      };
    }
  ) [ $names ]
)"

nix eval \
  --no-update-lock-file \
  --option allow-import-from-derivation true \
  --option max-jobs 2 \
  --option cores 2 \
  --json "$flake#nixosConfigurations" \
  --apply "$expression" \
  > "$work/expected.json"

# Compare the published manifest with independent evaluation.
python3 -B cd/validate-release.py \
  --revision "$revision" \
  --manifest "$work/manifest.json" \
  --expected "$work/expected.json"

# Use the locally trusted signing key.
public_key=$(cat cd/cache-signing.pub)

[[ "$(git show "$revision:cd/cache-signing.pub")" == "$public_key" ]] ||
  fail "Candidate signing key differs from trusted key"

mapfile -t closures < <(
  jq -er '.systems[].closure' "$work/manifest.json"
)

# Verify that the complete signed closure inventory remains available.
echo "========== Verifying published closures =========="

nix store verify \
  --store "$cache" \
  --recursive \
  --no-contents \
  --sigs-needed 1 \
  --option trusted-public-keys "$public_key" \
  --option narinfo-cache-negative-ttl 0 \
  --option narinfo-cache-positive-ttl 0 \
  "${closures[@]}"

echo
echo "========== Release summary =========="
echo "Main:                $main"
echo "Previous production: $previous"
echo "Candidate:           $revision"
echo "Systems:             ${#closures[@]}"
echo "Cache:               $cache"

if [[ "$mode" == "--check" ]]; then
  echo "PASS: Release validated; production unchanged"
  exit 0
fi

# Promote the exact validated commit without force-pushing.
git push origin "$revision:refs/heads/production"

echo "PASS: Release $revision promoted to production"

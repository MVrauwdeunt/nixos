#!/usr/bin/env bash

set -euo pipefail

repo=$(git rev-parse --show-toplevel)
cd "$repo"

base=$(git rev-parse "${1:-HEAD^1}^{commit}")
head=$(git rev-parse "${2:-HEAD}^{commit}")
mode=${3:-}

if [[ -n "$mode" && "$mode" != "--selective" ]]; then
  echo "Unknown impact mode: $mode" >&2
  exit 1
fi

tmpDir=$(mktemp -d)
trap 'rm -rf "$tmpDir"' EXIT

scope=null

echo "Infrastructure impact analysis"
echo "Base: $base"
echo "Head: $head"
echo

if [[ "$mode" == "--selective" ]]; then
  python3 -B ci/plan-impact.py "$base" "$head" \
    > "$tmpDir/scope.json"

  jq -e 'type == "object" and has("hosts") and
    (.reason | type == "string")' \
    "$tmpDir/scope.json" >/dev/null

  scope=$(jq -c '.hosts' "$tmpDir/scope.json")

  echo "Scope reason: $(jq -r '.reason' "$tmpDir/scope.json")"
fi

if [[ "$scope" == "null" ]]; then
  echo "Impact scope: full"
else
  jq -e 'type == "array" and length > 0 and
    all(.[]; type == "string" and test("^[a-z][a-z0-9-]*$")) and
    length == (unique | length)' <<< "$scope" >/dev/null

  echo "Impact scope: selective $scope"
fi

evaluate() {
  local revision="$1"

  nix eval \
    --json \
    --no-update-lock-file \
    "git+file://${repo}?rev=${revision}#nixosConfigurations" \
    --apply "hosts: let
      names = builtins.fromJSON ''$scope'';

      selected = if names == null then hosts
        else builtins.listToAttrs
          (builtins.map
            (name: {
              inherit name;
              value = builtins.getAttr name hosts;
            })
            names);

      in {
        names = builtins.attrNames hosts;
        deployNodes = if names == null then []
          else builtins.attrNames
            (builtins.getFlake \"git+file://${repo}?rev=${revision}\").deploy.nodes;

        systems = builtins.mapAttrs
          (name: host: host.config.system.build.toplevel.drvPath)
          selected;
      }"
}

evaluate_selected_head() {
  nix eval \
    --no-update-lock-file \
    --option allow-import-from-derivation false \
    --json \
    --file ci/validate-hosts.nix \
    --apply "f: f {
      flakeRef = \"git+file://${repo}?rev=${head}\";
      scopeJSON = ''$scope'';
    }"
}

# Validate the selected results before generating an impact report.
validate_selected_results() {
  jq -en --argjson scope "$scope" \
    --slurpfile base "$tmpDir/base.json" \
    --slurpfile head "$tmpDir/head.json" '
      ($base[0].names == $head[0].names) and
      (($base[0].systems | keys) == ($scope | sort)) and
      (($head[0].systems | keys) == ($scope | sort)) and
      all($base[0].systems[], $head[0].systems[];
        type == "string" and endswith(".drv")) and
      ($base[0].deployNodes | type == "array") and
      all($base[0].deployNodes[]; type == "string") and
      ($base[0].deployNodes == $head[0].deployNodes) and
      ($head[0].deployChecks | type == "object") and
      (if ([ $scope[] | . as $name |
        select($base[0].deployNodes | index($name) != null) ] | length > 0)
      then
        ($head[0].deployChecks | keys) == ["deploy-activate", "deploy-schema"]
      else
        ($head[0].deployChecks | keys) == []
      end) and
      all($head[0].deployChecks[];
        type == "string" and endswith(".drv"))
    ' >/dev/null
}

if [[ "$scope" != "null" ]]; then
  echo "Evaluating base configuration..."
  if evaluate "$base" > "$tmpDir/base.json" &&
    echo "Evaluating head configuration..." &&
    evaluate_selected_head > "$tmpDir/head.json" &&
    validate_selected_results; then
    echo "Selected host and deploy check derivations evaluated."
  else
    echo "Selective validation unavailable; falling back to full impact evaluation."
    scope=null
    echo "Impact scope: full"
  fi
fi

if [[ "$scope" == "null" ]]; then
  echo "Evaluating base configuration..."
  evaluate "$base" > "$tmpDir/base.json"

  echo "Evaluating head configuration..."
  evaluate "$head" > "$tmpDir/head.json"
fi

jq -n \
  --slurpfile base "$tmpDir/base.json" \
  --slurpfile head "$tmpDir/head.json" '
  $base[0] as $b |
  $head[0] as $h |

  (($b.names + $h.names) | unique) |
  map(
    . as $host |
    {
      host: $host,
      status: (
        if ($b.names | index($host) | not) then "ADDED"
        elif ($h.names | index($host) | not) then "REMOVED"
        elif (($b.systems | has($host) | not) or
              ($h.systems | has($host) | not))
          then "NOT_EVALUATED"
        elif $b.systems[$host] != $h.systems[$host]
          then "CHANGED"
        else "UNCHANGED"
        end
      )
    }
  )
' > "$tmpDir/impact.json"

echo
echo "=== Infrastructure impact report ==="
echo

printf "%-24s %s\n" "HOST" "STATUS"
printf "%-24s %s\n" "------------------------" "----------"

jq -r '.[] | [.host, .status] | @tsv' \
  "$tmpDir/impact.json" |
while IFS=$'\t' read -r host status; do
  printf "%-24s %s\n" "$host" "$status"
done

echo

jq -r '
  "Total systems: \(length)",
  "Changed:       \([.[] | select(.status == "CHANGED")] | length)",
  "Unchanged:     \([.[] | select(.status == "UNCHANGED")] | length)",
  "Added:         \([.[] | select(.status == "ADDED")] | length)",
  "Removed:       \([.[] | select(.status == "REMOVED")] | length)",
  "Not evaluated: \([.[] | select(.status == "NOT_EVALUATED")] | length)"
' "$tmpDir/impact.json"

# Publish the final validated scope.
if [[ "$scope" != "null" ]]; then
  echo "Selected host and deploy checks completed; other hosts were not evaluated."
  validation_scope=selective
else
  validation_scope=full
fi

if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
  printf 'validation_scope=%s\n' "$validation_scope" >> "$GITHUB_OUTPUT"
fi

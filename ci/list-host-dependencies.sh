#!/usr/bin/env bash
set -euo pipefail

repo=$(git rev-parse --show-toplevel)
cd "$repo"

revision=$(git rev-parse --verify "${1:-HEAD}^{commit}")
ref="git+file://${repo}?rev=${revision}"

source_path=$(nix flake metadata \
  --no-update-lock-file --json "$ref" | jq -er '.path')

# Read module imports and effective OCI image references without building.
nix eval \
  --no-update-lock-file \
  --option allow-import-from-derivation false \
  --json "$ref#nixosConfigurations" \
  --apply '
    hosts:
    let
      files = nodes:
        builtins.concatMap
          (node: [ (toString node.file) ] ++ files node.imports)
          nodes;
    in
      builtins.mapAttrs
        (_: host: {
          modules = files host.graph;
          images = builtins.mapAttrs
            (_: container: container.image)
            host.config.virtualisation.oci-containers.containers;
        })
        hosts
  ' | jq -e --arg root "$source_path/" '
    map_values(
      .modules |= (
        map(select(startswith($root)) | ltrimstr($root)) | unique
      )
    ) |
    if type == "object" and length > 0 and
      all(.[]; (.modules | type == "array") and
        (.images | type == "object") and
        all(.images[]; type == "string"))
    then .
    else error("Invalid host dependency inventory")
    end
  '

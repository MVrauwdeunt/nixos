#!/usr/bin/env bash
set -euo pipefail

export LC_ALL=C

# Resolve the repository root.
repo_root=$(git rev-parse --show-toplevel)
cd "$repo_root"

# Require explicit base and head revisions.
if [[ $# -ne 2 ]]; then
    echo "Usage: $0 <base-revision> <head-revision>" >&2
    exit 1
fi

base_revision="$1"
head_revision="$2"

# Create temporary inventory files.
temp_dir=$(mktemp -d)
trap 'rm -rf -- "$temp_dir"' EXIT

# Generate inventories for both revisions.
bash ci/list-container-images.sh "$base_revision" \
    > "$temp_dir/base.txt"

bash ci/list-container-images.sh "$head_revision" \
    > "$temp_dir/head.txt"

# Return only new or changed image references.
comm -13 "$temp_dir/base.txt" "$temp_dir/head.txt"

#!/usr/bin/env bash
set -euo pipefail

export LC_ALL=C

# Resolve the repository root.
repo_root=$(git rev-parse --show-toplevel)
cd "$repo_root"

# Allow inventory generation for a specific Git revision.
revision="${1:-HEAD}"

# Match explicit container registry references.
image_pattern='(docker\.io|ghcr\.io|lscr\.io|codeberg\.org|docker\.stirlingpdf\.com)/[a-zA-Z0-9._/-]+(:[a-zA-Z0-9._-]+)?(@sha256:[a-f0-9]{64})?'

# Validate the requested Git revision.
git rev-parse --verify "${revision}^{commit}" >/dev/null

# Extract image references and remove duplicates.
git grep \
    --no-color \
    -h \
    --only-matching \
    --extended-regexp \
    "$image_pattern" \
    "$revision" \
    -- '*.nix' |
    sort -u

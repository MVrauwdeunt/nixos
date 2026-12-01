#!/usr/bin/env bash
set -euo pipefail

export LC_ALL=C

if [[ $# -ne 2 ]]; then
    echo "Usage: $0 <report-directory> <sbom-directory>" >&2
    exit 1
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

report_dir="$1"
sbom_dir="$2"

if [[ ! -d "$report_dir" ]]; then
    echo "ERROR: Report directory not found." >&2
    exit 1
fi

mkdir -p "$sbom_dir"

summary="$sbom_dir/summary.md"

total=0
successful=0
failed=0
total_components=0

# Initialize the Markdown report.
cat > "$summary" <<'EOF'
# CycloneDX SBOM generation

| Image | Components | SBOM status |
|---|---:|---|
EOF

# Expand only existing JSON report files.
shopt -s nullglob

for report in "$report_dir"/*.json; do
    total=$((total + 1))

    image_id=$(basename "$report" .json)
    sbom="$sbom_dir/$image_id.cdx.json"

    image=$(jq -r '.ArtifactName // "unknown"' "$report")

    echo "=== Generating SBOM for $image ==="

    # Convert existing scan results without scanning the image again.
    if env -u GITHUB_TOKEN trivy convert \
        --format cyclonedx \
        --output "$sbom.tmp" \
        "$report" \
        && python3 "$script_dir/sbom_normalizer.py" \
            "$sbom.tmp" "$sbom.tmp" \
        && jq -e '
            type == "object"
            and .bomFormat == "CycloneDX"
            and (.specVersion | type == "string")
            and (.metadata.component | type == "object")
            and ((.components // []) | type == "array")
        ' "$sbom.tmp" >/dev/null \
        && cyclonedx validate \
            --input-file "$sbom.tmp" \
            --input-format json \
            --input-version v1_7 \
            --fail-on-errors; then

        mv -- "$sbom.tmp" "$sbom"

        components=$(jq '(.components // []) | length' "$sbom")

        successful=$((successful + 1))
        total_components=$((total_components + components))

        # Preserve literal Markdown backticks.
        # shellcheck disable=SC2016
        printf '| `%s` | %s | PASS |\n' \
            "$image" "$components" >> "$summary"

        echo "Components: $components"
    else
        failed=$((failed + 1))

        rm -f -- "$sbom.tmp" "$sbom"

        # Preserve literal Markdown backticks.
        # shellcheck disable=SC2016
        printf '| `%s` | - | ERROR |\n' \
            "$image" >> "$summary"

        echo "ERROR: SBOM generation failed for $image" >&2
    fi
done

# Append aggregate SBOM statistics.
cat >> "$summary" <<EOF

## Summary

- Reports selected: $total
- Successful conversions: $successful
- Failed conversions: $failed
- Components detected: $total_components
EOF

echo
cat "$summary"

# Fail if no reports were available.
if [[ "$total" -eq 0 ]]; then
    echo "ERROR: No vulnerability reports available." >&2
    exit 1
fi

# Fail on technical conversion errors.
if [[ "$failed" -gt 0 ]]; then
    exit 1
fi

exit 0
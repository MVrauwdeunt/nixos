#!/usr/bin/env bash
set -euo pipefail

export LC_ALL=C

if [[ $# -ne 2 ]]; then
    echo "Usage: $0 <image-list> <report-directory>" >&2
    exit 1
fi

image_list="$1"
report_dir="$2"
cache_dir="${TRIVY_CACHE_DIR:-$HOME/.cache/trivy}"
freeze_db="${TRIVY_FREEZE_DB:-0}"

if [[ ! -f "$image_list" ]]; then
    echo "ERROR: Image inventory not found." >&2
    exit 1
fi

if [[ "$freeze_db" != "0" && "$freeze_db" != "1" ]]; then
    echo "ERROR: TRIVY_FREEZE_DB must be 0 or 1." >&2
    exit 1
fi

mkdir -p "$report_dir" "$cache_dir"

summary="$report_dir/summary.md"

total=0
successful=0
failed=0
total_high=0
total_critical=0

db_args=()

# Initialize the Markdown report.
cat > "$summary" <<'EOF'
# Container vulnerability scan

| Image | HIGH | CRITICAL | Scan status |
|---|---:|---:|---|
EOF

# Prepare a shared database snapshot for comparative scans.
# Do not download databases when the inventory is empty.
if [[ "$freeze_db" == "1" ]] && grep -q '[^[:space:]]' "$image_list"; then
    if [[ "${TRIVY_DB_PREPARED:-0}" == "1" ]]; then
        echo "Using previously prepared Trivy databases."
    else
    echo "=== Preparing frozen Trivy databases ==="

    echo "Downloading vulnerability database..."

    if ! env -u GITHUB_TOKEN trivy image \
        --cache-dir "$cache_dir" \
        --timeout 15m \
        --skip-version-check \
        --no-progress \
        --download-db-only; then

        echo "ERROR: Vulnerability database download failed." >&2
        exit 1
    fi

    echo "Downloading Java database..."

    if ! env -u GITHUB_TOKEN trivy image \
        --cache-dir "$cache_dir" \
        --timeout 15m \
        --skip-version-check \
        --no-progress \
        --download-java-db-only; then

        echo "ERROR: Java database download failed." >&2
        exit 1
    fi

    fi

    db_args=(
        --skip-db-update
        --skip-java-db-update
    )

    echo "Database snapshot prepared."
    echo "Database updates disabled for subsequent scans."
fi

# Scan each image independently.
while IFS= read -r image || [[ -n "$image" ]]; do
    [[ -z "$image" ]] && continue

    total=$((total + 1))

    # Generate a unique filename for the exact image reference.
    image_id=$(printf '%s' "$image" | sha256sum)
    image_id="${image_id%% *}"

    report="$report_dir/$image_id.json"

    echo "=== Scanning $image ==="

    # Prevent Forgejo credentials from being used for GHCR authentication.
    # Include all detected packages for subsequent SBOM generation.
    if env -u GITHUB_TOKEN trivy image \
        --cache-dir "$cache_dir" \
        "${db_args[@]}" \
        --image-src remote \
        --timeout 15m \
        --platform linux/amd64 \
        --scanners vuln \
        --severity HIGH,CRITICAL \
        --list-all-pkgs \
        --exit-code 0 \
        --skip-version-check \
        --no-progress \
        --format json \
        --output "$report.tmp" \
        "$image" \
        && jq -e 'type == "object" and has("SchemaVersion")' \
            "$report.tmp" >/dev/null; then

        mv -- "$report.tmp" "$report"

        high=$(jq '[.Results[]?.Vulnerabilities[]?
            | select(.Severity == "HIGH")] | length' "$report")

        critical=$(jq '[.Results[]?.Vulnerabilities[]?
            | select(.Severity == "CRITICAL")] | length' "$report")

        successful=$((successful + 1))
        total_high=$((total_high + high))
        total_critical=$((total_critical + critical))

        # Preserve literal Markdown backticks.
        # shellcheck disable=SC2016
        printf '| `%s` | %s | %s | PASS |\n' \
            "$image" "$high" "$critical" >> "$summary"

        echo "HIGH: $high | CRITICAL: $critical"
    else
        failed=$((failed + 1))

        rm -f -- "$report.tmp" "$report"

        # Preserve literal Markdown backticks.
        # shellcheck disable=SC2016
        printf '| `%s` | - | - | ERROR |\n' \
            "$image" >> "$summary"

        echo "ERROR: Scan failed for $image" >&2
    fi
done < "$image_list"

# Append aggregate scan statistics.
cat >> "$summary" <<EOF

## Summary

- Images selected: $total
- Successful scans: $successful
- Failed scans: $failed
- HIGH findings: $total_high
- CRITICAL findings: $total_critical
- Database freeze: $freeze_db
EOF

echo
cat "$summary"

# Fail on technical errors, not vulnerability findings.
if [[ "$failed" -gt 0 ]]; then
    exit 1
fi

exit 0

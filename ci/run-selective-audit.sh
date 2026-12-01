#!/usr/bin/env bash
set -euo pipefail

export LC_ALL=C

if [[ $# -lt 2 || $# -gt 3 ]]; then
    echo "Usage: $0 <inventory> <workspace> [baseline]" >&2
    exit 1
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

inventory="$(realpath "$1")"
workspace="$(realpath -m "$2")"
baseline="${3:-}"

if [[ ! -s "$inventory" ]]; then
    echo "ERROR: Empty or missing inventory." >&2
    exit 1
fi

if [[ -e "$workspace" ]]; then
    echo "ERROR: Workspace already exists." >&2
    exit 1
fi

mkdir -p "$workspace"

plan_dir="$workspace/plan"
reused_dir="$workspace/reused"
report_dir="$workspace/full-reports"
sbom_dir="$workspace/full-sbom"
artifact_dir="$workspace/artifact"

export TRIVY_CACHE_DIR="${TRIVY_CACHE_DIR:-$workspace/cache}"
export TRIVY_FREEZE_DB=1

started_at=$(date -u '+%Y-%m-%dT%H:%M:%SZ')
trivy_version=$(trivy --version | sed -n '1p')

planner_args=(
    "$inventory"
    "$plan_dir"
    --trivy-version "$trivy_version"
)

if [[ -n "$baseline" ]]; then
    baseline="$(realpath "$baseline")"
    planner_args+=(--baseline "$baseline")
else
    baseline="$workspace/no-baseline"
fi

if [[ "${FORCE_FULL_SCAN:-0}" == "1" ]]; then
    planner_args+=(--force-full)
fi

echo "=== Planning selective audit ==="

python3 -B "$script_dir/plan-selective-scan.py" \
    "${planner_args[@]}"

echo "=== Preparing frozen Trivy databases ==="

for option in --download-db-only --download-java-db-only; do
    env -u GITHUB_TOKEN -u FORGEJO_TOKEN trivy image \
        --cache-dir "$TRIVY_CACHE_DIR" \
        --timeout 15m \
        --skip-version-check \
        --no-progress \
        "$option"
done

export TRIVY_DB_PREPARED=1

# Record the database snapshot before either scan method.
sha256sum \
    "$TRIVY_CACHE_DIR/db/trivy.db" \
    "$TRIVY_CACHE_DIR/java-db/trivy-java.db" \
    > "$workspace/database.sha256"

echo "=== Rescanning historical SBOMs ==="

python3 -B "$script_dir/scan-sboms.py" \
    "$plan_dir/plan.json" \
    "$baseline" \
    "$reused_dir" \
    --cache-dir "$TRIVY_CACHE_DIR"

sha256sum -c "$workspace/database.sha256"

mkdir -p "$report_dir" "$sbom_dir"

if [[ -s "$reused_dir/image-scans.txt" ]]; then
    echo "=== Scanning remaining container images ==="

    bash "$script_dir/scan-container-images.sh" \
        "$reused_dir/image-scans.txt" \
        "$report_dir"

    echo "=== Generating new SBOMs ==="

    bash "$script_dir/generate-sboms.sh" \
        "$report_dir" \
        "$sbom_dir"
else
    echo "All images covered by historical SBOMs."
    echo "Skipping full image scans and SBOM generation."
fi

echo "=== Verifying frozen databases ==="

sha256sum -c "$workspace/database.sha256"

echo "=== Assembling complete security audit ==="

python3 -B "$script_dir/assemble-selective-audit.py" \
    "$plan_dir/plan.json" \
    "$reused_dir" \
    "$report_dir" \
    "$sbom_dir" \
    "$artifact_dir"

finished_at=$(date -u '+%Y-%m-%dT%H:%M:%SZ')

image_count=$(wc -l < "$artifact_dir/images.txt")

report_count=$(find "$artifact_dir/reports" \
    -maxdepth 1 -type f -name '*.json' | wc -l)

sbom_count=$(find "$artifact_dir/sbom" \
    -maxdepth 1 -type f -name '*.cdx.json' | wc -l)

if [[ "$image_count" -ne "$report_count" ]] ||
   [[ "$image_count" -ne "$sbom_count" ]]; then
    echo "ERROR: Incomplete audit inventory." >&2
    exit 1
fi

jq -n \
    --arg revision "$(git rev-parse HEAD)" \
    --arg branch "main" \
    --arg run_id "${GITHUB_RUN_ID:-unknown}" \
    --arg run_attempt "${GITHUB_RUN_ATTEMPT:-unknown}" \
    --arg started_at "$started_at" \
    --arg finished_at "$finished_at" \
    --arg trivy_version "$trivy_version" \
    --argjson images_selected "$image_count" \
    --argjson reports_generated "$report_count" \
    --argjson sboms_generated "$sbom_count" \
    '{
        revision: $revision,
        branch: $branch,
        run_id: $run_id,
        run_attempt: $run_attempt,
        started_at: $started_at,
        finished_at: $finished_at,
        trivy_version: $trivy_version,
        platform: "linux/amd64",
        images_selected: $images_selected,
        reports_generated: $reports_generated,
        sboms_generated: $sboms_generated,
        scan_exit_code: 0,
        sbom_exit_code: 0
    }' > "$artifact_dir/metadata.json"

echo
echo "=== Selective audit statistics ==="

cat "$reused_dir/scan-statistics.json"

echo
echo "=== Complete audit available ==="
echo "$artifact_dir"

if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
    {
        echo "# Selective container security audit"
        echo
        echo "## Scan statistics"
        echo
        echo '```json'
        cat "$reused_dir/scan-statistics.json"
        echo '```'
        echo
        cat "$artifact_dir/reports/summary.md"
        echo
        cat "$artifact_dir/sbom/summary.md"
    } >> "$GITHUB_STEP_SUMMARY"
fi

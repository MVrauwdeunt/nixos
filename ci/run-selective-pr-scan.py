#!/usr/bin/env python3
"""Scan only PR-selected images, reusing trusted historical SBOMs."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

from audit_common import REPORTS, ENGINE, load_module, require

PLANNER = load_module("plan-selective-scan.py")
SCANNER = load_module("scan-sboms.py")
ASSEMBLER = load_module("assemble-selective-audit.py")


def database_hashes(cache):
    hashes = {}
    for name in ("db/trivy.db", "java-db/trivy-java.db"):
        with (cache / name).open("rb") as handle:
            hashes[name] = hashlib.file_digest(
                handle, "sha256"
            ).hexdigest()
    return hashes


def verify_databases(cache, expected):
    require(
        database_hashes(cache) == expected,
        "Frozen Trivy database changed",
    )


def full_scan(inventory, reports, cache):
    env = os.environ.copy()

    for name in ("GITHUB_TOKEN", "FORGEJO_TOKEN"):
        env.pop(name, None)

    env.update(
        TRIVY_CACHE_DIR=str(cache),
        TRIVY_FREEZE_DB="1",
        TRIVY_DB_PREPARED="1",
    )

    subprocess.run([
        "bash",
        str(Path(__file__).with_name(
            "scan-container-images.sh"
        )),
        str(inventory),
        str(reports),
    ], env=env, check=True)


def publish_reports(images, reused, fresh, destination):
    reports = ASSEMBLER.collect_files(
        {
            REPORTS.image_id(image) + ".json"
            for image in images
        },
        ASSEMBLER.read_files(reused, ".json"),
        ASSEMBLER.read_files(fresh, ".json"),
    )

    lines = [
        "# Container vulnerability scan",
        "",
        "| Image | HIGH | CRITICAL | Scan method |",
        "|---|---:|---:|---|",
    ]

    high_total = critical_total = 0
    methods = {}

    for image in images:
        name = REPORTS.image_id(image) + ".json"
        path = reports[name]

        report = REPORTS.load_image_report(
            path.parent, image
        )

        ENGINE.extract_findings(report)

        findings = [
            vulnerability
            for result in report["Results"]
            for vulnerability in (
                result.get("Vulnerabilities") or []
            )
        ]

        high = sum(
            v.get("Severity") == "HIGH"
            for v in findings
        )

        critical = sum(
            v.get("Severity") == "CRITICAL"
            for v in findings
        )

        high_total += high
        critical_total += critical

        method = (
            "sbom" if path.parent == reused else "image"
        )

        methods[image] = method

        lines.append(
            f"| `{image}` | {high} | {critical} | {method} |"
        )

    lines.extend([
        "",
        "## Summary",
        "",
        f"- Images selected: {len(images)}",
        f"- Successful scans: {len(images)}",
        "- Failed scans: 0",
        f"- HIGH findings: {high_total}",
        f"- CRITICAL findings: {critical_total}",
        "- Database freeze: 1",
    ])

    destination.mkdir(parents=True, exist_ok=True)

    require(
        not any(destination.iterdir()),
        "Report directory is not empty",
    )

    for name, path in reports.items():
        shutil.copyfile(path, destination / name)

    (destination / "summary.md").write_text(
        "\n".join(lines) + "\n"
    )

    return methods


def run(
    plan,
    inventory,
    workspace,
    destination,
    cache,
    baseline=None,
    trivy_version=None,
):
    expected = REPORTS.validate_plan(plan)
    images = inventory.read_text().splitlines()

    require(
        len(images) == len(set(images))
        and set(images) == expected,
        "PR comparison plan and scan list differ",
    )

    images = sorted(images)

    require(
        not workspace.exists(),
        "PR scan workspace already exists",
    )

    workspace.mkdir(parents=True)

    reused = workspace / "reused"
    fresh = workspace / "full-reports"
    fresh.mkdir()

    snapshot = {}

    if images:
        if trivy_version is None:
            trivy_version = subprocess.check_output(
                ["trivy", "--version"],
                text=True,
            ).splitlines()[0]

        selection = PLANNER.plan_scans(
            images,
            baseline=baseline,
            trivy_version=trivy_version,
        )

        SCANNER.prepare_databases(cache)
        snapshot = database_hashes(cache)

        stats = SCANNER.run_plan(
            selection,
            baseline or workspace / "no-baseline",
            reused,
            cache,
        )

        verify_databases(cache, snapshot)

        remaining = reused / "image-scans.txt"

        if remaining.read_text().strip():
            full_scan(remaining, fresh, cache)

        verify_databases(cache, snapshot)

        baseline_id = selection["baseline_run_id"]

    else:
        stats = dict(
            images_selected=0,
            sbom_scans_successful=0,
            full_image_scans_required=0,
            sbom_scan_failures=0,
        )

        baseline_id = None

    methods = publish_reports(
        images,
        reused / "reports",
        fresh,
        destination,
    )

    require(
        sum(
            method == "sbom"
            for method in methods.values()
        ) == stats["sbom_scans_successful"],
        "SBOM scan count mismatch",
    )

    require(
        sum(
            method == "image"
            for method in methods.values()
        ) == stats["full_image_scans_required"],
        "Full scan count mismatch",
    )

    result = dict(
        stats,
        baseline_run_id=baseline_id,
        trivy_version=trivy_version,
        platform="linux/amd64",
        database_sha256=snapshot,
        methods=methods,
    )

    print(json.dumps(result, indent=2))

    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument("plan", type=Path)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("reports", type=Path)

    parser.add_argument(
        "--cache-dir",
        required=True,
        type=Path,
    )

    parser.add_argument("--baseline", type=Path)

    parser.add_argument(
        "--statistics",
        required=True,
        type=Path,
    )

    args = parser.parse_args()

    result = run(
        json.loads(args.plan.read_text()),
        args.inventory,
        args.workspace,
        args.reports,
        args.cache_dir,
        args.baseline,
    )

    args.statistics.write_text(
        json.dumps(result, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()

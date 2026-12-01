#!/usr/bin/env python3
"""Rescan trusted historical SBOMs using frozen Trivy databases."""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from audit_common import DIGEST, ENGINE, REPORTS, require


def execute(command):
    env = os.environ.copy()
    env.pop("GITHUB_TOKEN", None)
    env.pop("FORGEJO_TOKEN", None)

    subprocess.run(
        command,
        env=env,
        check=True,
    )


def prepare_databases(cache):
    cache.mkdir(parents=True, exist_ok=True)

    for option in (
        "--download-db-only",
        "--download-java-db-only",
    ):
        execute([
            "trivy", "image",
            "--cache-dir", str(cache),
            "--timeout", "15m",
            "--skip-version-check",
            "--no-progress",
            option,
        ])


def scan_sbom(entry, baseline, reports, sboms, cache):
    image = entry["image"]
    image_id = REPORTS.image_id(image)

    require(
        entry["image_id"] == image_id,
        "Invalid image ID in scan plan",
    )

    _, separator, digest = image.partition("@")

    require(
        separator and DIGEST.fullmatch(digest),
        "Expected immutable image reference",
    )

    # Derive the source from the trusted baseline.
    source = baseline / "sbom" / f"{image_id}.cdx.json"

    require(
        source.is_file() and not source.is_symlink(),
        "Missing or unsafe source SBOM",
    )

    require(
        source.resolve() == Path(entry["sbom"]).resolve(),
        "Unexpected SBOM source",
    )

    previous = REPORTS.load_image_report(
        baseline / "reports",
        image,
    )

    bom = json.loads(source.read_text())

    require(
        bom["bomFormat"] == "CycloneDX"
        and bom["specVersion"] == "1.7"
        and bom["metadata"]["component"]["name"] == image,
        "SBOM identity mismatch",
    )

    execute([
        "cyclonedx", "validate",
        "--input-file", str(source),
        "--input-format", "json",
        "--input-version", "v1_7",
        "--fail-on-errors",
    ])

    with tempfile.TemporaryDirectory(
        dir=reports,
        prefix=".sbom-scan-",
    ) as temporary:

        temporary = Path(temporary)
        raw = temporary / "report.json"

        execute([
            "trivy", "sbom",
            "--cache-dir", str(cache),
            "--skip-db-update",
            "--skip-java-db-update",
            "--skip-version-check",
            "--no-progress",
            "--timeout", "15m",
            "--scanners", "vuln",
            "--severity", "HIGH,CRITICAL",
            "--list-all-pkgs",
            "--exit-code", "0",
            "--format", "json",
            "--output", str(raw),
            str(source),
        ])

        report = json.loads(raw.read_text())

        require(
            report.get("SchemaVersion") == 2,
            "Unsupported SBOM scan report",
        )

        require(
            isinstance(report.get("Results"), list)
            and bool(report["Results"]),
            "Missing SBOM scan results",
        )

        # Preserve verified image identity from the historical report.
        # Vulnerability results always originate from the current scan.
        report["ArtifactName"] = image
        report["ArtifactType"] = "container_image"

        metadata = report.get("Metadata") or {}
        previous_metadata = previous.get("Metadata") or {}

        for field in (
            "ImageID",
            "RepoTags",
            "RepoDigests",
            "DiffIDs",
            "ImageConfig",
        ):
            if field in previous_metadata:
                metadata[field] = previous_metadata[field]

        report["Metadata"] = metadata

        ENGINE.validate_report(report)
        ENGINE.extract_findings(report)

        raw.write_text(
            json.dumps(report, indent=2) + "\n"
        )

        # Preserve the original validated package inventory.
        # Do not regenerate a SBOM from a SBOM scan report.
        staged_sbom = temporary / "original.cdx.json"
        shutil.copyfile(source, staged_sbom)

        staged_sbom.replace(
            sboms / f"{image_id}.cdx.json"
        )

        raw.replace(
            reports / f"{image_id}.json"
        )

    print(f"PASS: {image}", flush=True)


def run_plan(plan, baseline, output, cache):
    reports = output / "reports"
    sboms = output / "sbom"

    reports.mkdir(parents=True, exist_ok=True)
    sboms.mkdir(parents=True, exist_ok=True)

    entries = plan["entries"]

    successful = []
    fallback = []

    for entry in entries:
        image = entry["image"]

        if entry["method"] == "image":
            fallback.append(image)
            continue

        require(
            entry["method"] == "sbom",
            "Unknown scan method",
        )

        print(f"=== Rescanning SBOM: {image} ===", flush=True)

        try:
            scan_sbom(
                entry,
                baseline,
                reports,
                sboms,
                cache,
            )

            successful.append(image)

        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            subprocess.CalledProcessError,
        ) as error:

            print(
                f"FALLBACK: {image}: {error}",
                flush=True,
            )

            image_id = REPORTS.image_id(image)

            (reports / f"{image_id}.json").unlink(
                missing_ok=True
            )

            (sboms / f"{image_id}.cdx.json").unlink(
                missing_ok=True
            )

            fallback.append(image)

    (output / "image-scans.txt").write_text(
        "".join(image + "\n" for image in fallback)
    )

    result = {
        "images_selected": len(entries),
        "sbom_scans_successful": len(successful),
        "full_image_scans_required": len(fallback),
        "sbom_scan_failures": (
            sum(e["method"] == "sbom" for e in entries)
            - len(successful)
        ),
    }

    (output / "scan-statistics.json").write_text(
        json.dumps(result, indent=2) + "\n"
    )

    print(json.dumps(result, indent=2))

    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument("plan", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cache-dir", required=True, type=Path)
    parser.add_argument("--prepare-db", action="store_true")

    args = parser.parse_args()

    plan = json.loads(args.plan.read_text())

    require(
        plan.get("schema_version") == 1,
        "Unsupported scan plan",
    )

    require(
        not args.output.exists(),
        "Output directory already exists",
    )

    if args.prepare_db:
        prepare_databases(args.cache_dir)

    run_plan(
        plan,
        args.baseline,
        args.output,
        args.cache_dir,
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

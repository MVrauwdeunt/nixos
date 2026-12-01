#!/usr/bin/env python3
"""Plan selective container scans using trusted historical SBOMs."""

import argparse
import json
from pathlib import Path

from audit_common import (
    DIGEST,
    REPORTS,
    load_audit,
    require,
)


def load_inventory(path):
    images = [
        line.strip()
        for line in Path(path).read_text().splitlines()
        if line.strip()
    ]

    require(bool(images), "Empty container inventory")

    require(
        len(images) == len(set(images)),
        "Duplicate inventory references",
    )

    return sorted(images)


def valid_sbom(path, image):
    if not path.is_file() or path.is_symlink():
        return False

    try:
        bom = json.loads(path.read_text())

        return (
            bom["bomFormat"] == "CycloneDX"
            and bom["specVersion"] == "1.7"
            and bom["metadata"]["component"]["name"] == image
            and isinstance(bom.get("components", []), list)
        )

    except (OSError, ValueError, KeyError, TypeError):
        return False


def plan_scans(
    images,
    baseline=None,
    trivy_version=None,
    platform="linux/amd64",
    force_full=False,
):
    previous = set()
    metadata = {}
    baseline_path = None

    if baseline is not None:
        baseline_path = Path(baseline)
        metadata, _ = load_audit(baseline_path)

        previous = set(
            load_inventory(baseline_path / "images.txt")
        )

    entries = []

    for image in sorted(images):
        _, separator, digest = image.partition("@")

        method = "image"
        source = None

        if force_full:
            reason = "forced_full_scan"

        elif not separator or not DIGEST.fullmatch(digest):
            reason = "mutable_reference"

        elif baseline_path is None:
            reason = "no_baseline"

        elif metadata.get("platform") != platform:
            reason = "platform_changed"

        elif metadata.get("trivy_version") != trivy_version:
            reason = "trivy_version_changed"

        elif image not in previous:
            reason = "new_reference"

        else:
            filename = REPORTS.image_id(image) + ".cdx.json"
            sbom = baseline_path / "sbom" / filename

            if valid_sbom(sbom, image):
                method = "sbom"
                reason = "reusable_sbom"
                source = str(sbom.resolve())
            else:
                reason = "missing_or_invalid_sbom"

        entries.append({
            "image": image,
            "image_id": REPORTS.image_id(image),
            "method": method,
            "reason": reason,
            "sbom": source,
        })

    full = [
        entry["image"]
        for entry in entries
        if entry["method"] == "image"
    ]

    reuse = [
        entry["image"]
        for entry in entries
        if entry["method"] == "sbom"
    ]

    return {
        "schema_version": 1,
        "baseline_run_id": metadata.get("run_id"),
        "platform": platform,
        "trivy_version": trivy_version,
        "summary": {
            "images_selected": len(entries),
            "full_image_scans": len(full),
            "sbom_scans": len(reuse),
        },
        "entries": entries,
    }


def write_plan(result, output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)

    (output / "plan.json").write_text(
        json.dumps(result, indent=2) + "\n"
    )

    for method in ("image", "sbom"):
        images = [
            entry["image"]
            for entry in result["entries"]
            if entry["method"] == method
        ]

        (output / f"{method}-scans.txt").write_text(
            "".join(image + "\n" for image in images)
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument("inventory", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--trivy-version", required=True)
    parser.add_argument("--platform", default="linux/amd64")
    parser.add_argument("--force-full", action="store_true")

    args = parser.parse_args()

    result = plan_scans(
        load_inventory(args.inventory),
        baseline=args.baseline,
        trivy_version=args.trivy_version,
        platform=args.platform,
        force_full=args.force_full,
    )

    write_plan(result, args.output)

    print(json.dumps(result["summary"], indent=2))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

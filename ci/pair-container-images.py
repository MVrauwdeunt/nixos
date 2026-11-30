#!/usr/bin/env python3
"""Generate a container image comparison plan from Git revisions."""

import argparse
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path


SCHEMA_VERSION = 1

DIGEST_PATTERN = re.compile(
    r"@sha256:[a-f0-9]{64}$"
)


def repository_name(image):
    """Remove the image tag and digest."""

    reference = image.split("@", 1)[0]

    if ":" in reference.rsplit("/", 1)[-1]:
        reference = reference.rsplit(":", 1)[0]

    return reference


def is_pinned(image):
    """Check whether an image has an immutable SHA256 digest."""

    return bool(DIGEST_PATTERN.search(image))


def load_inventory(revision):
    """Reuse the existing Git-based inventory generator."""

    script = Path(__file__).with_name(
        "list-container-images.sh"
    )

    result = subprocess.run(
        ["bash", str(script), revision],
        check=True,
        capture_output=True,
        text=True,
    )

    return {
        line.strip()
        for line in result.stdout.splitlines()
        if line.strip()
    }


def group_images(images):
    """Group image references by their repository."""

    groups = defaultdict(set)

    for image in images:
        groups[repository_name(image)].add(image)

    return groups


def pair_images(baseline, candidate):
    """Classify image changes without guessing ambiguous pairs."""

    baseline = set(baseline)
    candidate = set(candidate)

    before_groups = group_images(baseline)
    after_groups = group_images(candidate)

    entries = []
    scan_images = set()

    repositories = (
        set(before_groups) | set(after_groups)
    )

    for repository in sorted(repositories):
        before = before_groups.get(repository, set())
        after = after_groups.get(repository, set())

        retained = before & after
        removed = before - after
        added = after - before

        for image in sorted(retained):
            entries.append({
                "status": (
                    "unchanged"
                    if is_pinned(image)
                    else "unresolved"
                ),
                "repository": repository,
                "baseline": image,
                "candidate": image,
                "reason": (
                    "Identical immutable reference"
                    if is_pinned(image)
                    else "Mutable reference may have changed"
                ),
            })

        # A replacement can only be inferred when both
        # inventories contain one reference for this repository.
        if len(before) == 1 and len(after) == 1:
            if len(removed) == 1 and len(added) == 1:
                old = next(iter(removed))
                new = next(iter(added))

                pinned = (
                    is_pinned(old) and is_pinned(new)
                )

                entries.append({
                    "status": (
                        "updated"
                        if pinned
                        else "unresolved"
                    ),
                    "repository": repository,
                    "baseline": old,
                    "candidate": new,
                    "reason": (
                        "Unique immutable repository pair"
                        if pinned
                        else "Baseline or candidate is mutable"
                    ),
                })

                scan_images.add(new)

                if pinned:
                    scan_images.add(old)

                continue

        # Multiple possible replacements require manual review.
        if removed and added:
            entries.append({
                "status": "ambiguous",
                "repository": repository,
                "baseline": sorted(removed),
                "candidate": sorted(added),
                "reason": (
                    "Multiple possible repository references"
                ),
            })

            scan_images.update(added)
            continue

        for image in sorted(added):
            entries.append({
                "status": "added",
                "repository": repository,
                "baseline": None,
                "candidate": image,
                "immutable": is_pinned(image),
                "reason": "New inventory reference",
            })

            scan_images.add(image)

        for image in sorted(removed):
            entries.append({
                "status": "removed",
                "repository": repository,
                "baseline": image,
                "candidate": None,
                "reason": "Removed inventory reference",
            })

    summary = {
        "baseline_images": len(baseline),
        "candidate_images": len(candidate),
        "updated": 0,
        "added": 0,
        "removed": 0,
        "unchanged": 0,
        "ambiguous": 0,
        "unresolved": 0,
        "images_to_scan": len(scan_images),
    }

    for entry in entries:
        summary[entry["status"]] += 1

    return {
        "schema_version": SCHEMA_VERSION,
        "summary": summary,
        "entries": entries,
        "scan_images": sorted(scan_images),
    }


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    parser.add_argument(
        "baseline",
        help="Baseline Git revision",
    )

    parser.add_argument(
        "candidate",
        help="Candidate Git revision",
    )

    parser.add_argument(
        "--json-output",
        type=Path,
        help="Write the comparison plan",
    )

    parser.add_argument(
        "--scan-list",
        type=Path,
        help="Write the unique image scan inventory",
    )

    args = parser.parse_args()

    baseline = load_inventory(args.baseline)
    candidate = load_inventory(args.candidate)

    plan = pair_images(baseline, candidate)

    plan["baseline_revision"] = args.baseline
    plan["candidate_revision"] = args.candidate

    output = json.dumps(plan, indent=2) + "\n"

    if args.json_output:
        args.json_output.write_text(
            output,
            encoding="utf-8",
        )

    if args.scan_list:
        args.scan_list.write_text(
            "".join(
                f"{image}\n"
                for image in plan["scan_images"]
            ),
            encoding="utf-8",
        )

    print(output, end="")

    # Pairing uncertainty is reported, not silently ignored.
    # Security policy enforcement is handled separately.
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as error:
        print(
            f"ERROR: Inventory generation failed: "
            f"{error.stderr or error}",
            file=sys.stderr,
        )
        sys.exit(1)
    except (OSError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
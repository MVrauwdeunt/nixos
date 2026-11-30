#!/usr/bin/env python3
"""Aggregate vulnerability deltas for a container image comparison plan."""

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path


SCHEMA_VERSION = 1

IMAGE_STATUSES = (
    "updated",
    "added",
    "removed",
    "unchanged",
    "ambiguous",
    "unresolved",
)

SEVERITIES = (
    "UNKNOWN",
    "LOW",
    "MEDIUM",
    "HIGH",
    "CRITICAL",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_engine():
    """Load the existing vulnerability comparison engine."""

    path = Path(__file__).with_name(
        "compare-vulnerabilities.py"
    )

    spec = importlib.util.spec_from_file_location(
        "vulnerability_engine",
        path,
    )

    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)

    return engine


ENGINE = load_engine()


def load_json(path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def image_id(image):
    """Match the filename convention of the Trivy scanner."""

    return hashlib.sha256(
        image.encode("utf-8")
    ).hexdigest()


def load_image_report(report_dir, image):
    """Load a report and verify its exact image identity."""

    path = report_dir / f"{image_id(image)}.json"

    require(
        path.is_file(),
        f"Missing scan report for {image}",
    )

    report = ENGINE.load_report(path)

    require(
        report["ArtifactName"] == image,
        f"Image reference mismatch in {path}",
    )

    return report


def zero_severities():
    return {
        severity: 0
        for severity in SEVERITIES
    }


def add_severities(target, source):
    for severity in SEVERITIES:
        target[severity] += source[severity]


def candidate_findings(report):
    """Extract current findings without inventing a baseline."""

    groups, raw_count, duplicates = (
        ENGINE.extract_findings(report)
    )

    findings = ENGINE.flatten(groups)

    return {
        "total": len(findings),
        "raw": raw_count,
        "duplicates": duplicates,
        "by_severity": ENGINE.severity_counts(findings),
        "findings": findings,
    }


def validate_plan(plan):
    """Validate the comparison plan and expected scan inventory."""

    require(
        isinstance(plan, dict)
        and plan.get("schema_version") == 1,
        "Unsupported comparison plan schema",
    )

    require(
        isinstance(plan.get("entries"), list),
        "Missing comparison plan entries",
    )

    require(
        isinstance(plan.get("scan_images"), list),
        "Missing scan inventory",
    )

    for image in plan["scan_images"]:
        require(
            isinstance(image, str) and bool(image),
            "Invalid scan image reference",
        )

    inventory = set(plan["scan_images"])

    require(
        len(inventory) == len(plan["scan_images"]),
        "Duplicate scan inventory references",
    )

    expected = set()

    for entry in plan["entries"]:
        require(
            isinstance(entry, dict),
            "Invalid comparison plan entry",
        )

        status = entry.get("status")
        baseline = entry.get("baseline")
        candidate = entry.get("candidate")

        require(
            status in IMAGE_STATUSES,
            f"Unsupported image status: {status}",
        )

        require(
            isinstance(entry.get("repository"), str)
            and bool(entry["repository"]),
            "Missing repository reference",
        )

        if status == "ambiguous":
            require(
                isinstance(baseline, list)
                and isinstance(candidate, list)
                and bool(baseline)
                and bool(candidate),
                "Invalid ambiguous image pair",
            )

            references = baseline + candidate

        else:
            references = [
                image
                for image in (baseline, candidate)
                if image is not None
            ]

        for image in references:
            require(
                isinstance(image, str) and bool(image),
                "Invalid image reference",
            )

            require(
                ENGINE.repository_name(image)
                == entry["repository"],
                f"Repository mismatch for {image}",
            )

        if status == "updated":
            require(
                baseline is not None
                and candidate is not None
                and baseline != candidate,
                "Invalid updated image pair",
            )

            require(
                all(
                    "@sha256:" in image
                    and len(image.rsplit("@sha256:", 1)[1]) == 64
                    and all(
                        char in "0123456789abcdef"
                        for char in image.rsplit("@sha256:", 1)[1]
                    )
                    for image in (baseline, candidate)
                ),
                "Updated image pair must be immutable",
            )

            expected.update((baseline, candidate))

        elif status == "added":
            require(
                baseline is None and candidate is not None,
                "Invalid added image",
            )

            expected.add(candidate)

        elif status == "removed":
            require(
                baseline is not None and candidate is None,
                "Invalid removed image",
            )

        elif status == "unchanged":
            require(
                baseline is not None and baseline == candidate,
                "Invalid unchanged image pair",
            )

        elif status == "unresolved":
            require(
                baseline is not None and candidate is not None,
                "Invalid unresolved image pair",
            )

            if baseline != candidate:
                expected.add(candidate)

        elif status == "ambiguous":
            expected.update(candidate)

    require(
        expected == inventory,
        "Comparison plan and scan inventory do not match",
    )

    return inventory


def aggregate(plan, report_dir):
    """Compare image pairs and preserve unpaired findings."""

    inventory = validate_plan(plan)

    reports = {
        image: load_image_report(report_dir, image)
        for image in sorted(inventory)
    }

    entries = []

    summary = {
        "image_entries": len(plan["entries"]),
        "images_scanned": len(reports),
        "image_statuses": {
            status: 0
            for status in IMAGE_STATUSES
        },
        "compared_pairs": 0,
        "incomplete_pairs": 0,
        "unresolved_changed": 0,
        "unresolved_retained": 0,
        "candidate_only_images": 0,
        "paired_baseline_findings": 0,
        "paired_candidate_findings": 0,
        "added_findings": 0,
        "removed_findings": 0,
        "unchanged_findings": 0,
        "changed_findings": 0,
        "severity_increased": 0,
        "ambiguous_groups": 0,
        "ambiguous_baseline_findings": 0,
        "ambiguous_candidate_findings": 0,
        "candidate_only_findings": 0,
        "added_by_severity": zero_severities(),
        "removed_by_severity": zero_severities(),
        "candidate_only_by_severity": zero_severities(),
        "ambiguous_candidate_by_severity": zero_severities(),
    }

    for planned in plan["entries"]:
        entry = dict(planned)

        status = entry["status"]
        baseline = entry["baseline"]
        candidate = entry["candidate"]

        summary["image_statuses"][status] += 1

        entry["delta"] = None
        entry["candidate_reports"] = []

        if status == "updated":
            delta = ENGINE.compare(
                reports[baseline],
                reports[candidate],
            )

            entry["delta"] = delta

            metrics = delta["summary"]

            summary["compared_pairs"] += 1

            if not metrics["comparison_complete"]:
                summary["incomplete_pairs"] += 1

            for target, source in (
                ("paired_baseline_findings", "baseline"),
                ("paired_candidate_findings", "candidate"),
                ("added_findings", "added"),
                ("removed_findings", "removed"),
                ("unchanged_findings", "unchanged"),
                ("changed_findings", "changed"),
                ("severity_increased", "severity_increased"),
                ("ambiguous_groups", "ambiguous_groups"),
                (
                    "ambiguous_baseline_findings",
                    "ambiguous_baseline",
                ),
                (
                    "ambiguous_candidate_findings",
                    "ambiguous_candidate",
                ),
            ):
                summary[target] += metrics[source]

            for severity_field in (
                "added_by_severity",
                "removed_by_severity",
                "ambiguous_candidate_by_severity",
            ):
                add_severities(
                    summary[severity_field],
                    metrics[severity_field],
                )

        elif status in ("added", "ambiguous", "unresolved"):
            if status == "unresolved":
                if baseline == candidate:
                    summary["unresolved_retained"] += 1
                else:
                    summary["unresolved_changed"] += 1

            candidates = (
                candidate
                if isinstance(candidate, list)
                else [candidate]
            )

            for image in candidates:
                if image not in reports:
                    continue

                # Retained mutable references have no planned scan.
                if status == "unresolved" and baseline == candidate:
                    continue

                findings = candidate_findings(reports[image])

                entry["candidate_reports"].append({
                    "image": image,
                    "immutable": bool(
                        "@sha256:" in image
                        and len(image.rsplit("@sha256:", 1)[1]) == 64
                        and all(
                            char in "0123456789abcdef"
                            for char in image.rsplit("@sha256:", 1)[1]
                        )
                    ),
                    **findings,
                })

                summary["candidate_only_images"] += 1
                summary["candidate_only_findings"] += (
                    findings["total"]
                )

                add_severities(
                    summary["candidate_only_by_severity"],
                    findings["by_severity"],
                )

        entries.append(entry)

    summary["paired_matching_complete"] = (
        summary["incomplete_pairs"] == 0
    )

    summary["changed_pairing_complete"] = (
        summary["image_statuses"]["ambiguous"] == 0
        and summary["unresolved_changed"] == 0
    )

    summary["mutable_candidate_images"] = sum(
        not report["immutable"]
        for entry in entries
        for report in entry["candidate_reports"]
    )

    return {
        "schema_version": SCHEMA_VERSION,
        "delta_schema_version": ENGINE.SCHEMA_VERSION,
        "baseline_revision": plan.get("baseline_revision"),
        "candidate_revision": plan.get("candidate_revision"),
        "summary": summary,
        "entries": entries,
    }


def markdown_report(result):
    """Generate a concise CI summary without hiding uncertainty."""

    summary = result["summary"]

    lines = [
        "# Container vulnerability delta",
        "",
        "## Image inventory",
        "",
        "| Status | Entries |",
        "|---|---:|",
    ]

    for status in IMAGE_STATUSES:
        lines.append(ENGINE.table_row([
            status,
            summary["image_statuses"][status],
        ]))

    lines.extend([
        "",
        f"Images scanned: {summary['images_scanned']}",
        f"Compared pairs: {summary['compared_pairs']}",
        f"Incomplete pairs: {summary['incomplete_pairs']}",
        "",
        "## Paired vulnerability findings",
        "",
        "| Metric | Findings |",
        "|---|---:|",
    ])

    for label, key in (
        ("Baseline", "paired_baseline_findings"),
        ("Candidate", "paired_candidate_findings"),
        ("Added", "added_findings"),
        ("Removed", "removed_findings"),
        ("Unchanged", "unchanged_findings"),
        ("Changed", "changed_findings"),
        ("Severity increased", "severity_increased"),
        ("Ambiguous groups", "ambiguous_groups"),
        ("Ambiguous baseline", "ambiguous_baseline_findings"),
        ("Ambiguous candidate", "ambiguous_candidate_findings"),
    ):
        lines.append(ENGINE.table_row([
            label,
            summary[key],
        ]))

    lines.extend([
        "",
        "## Severity overview",
        "",
        "| Severity | Added | Removed | Candidate only | Ambiguous candidate |",
        "|---|---:|---:|---:|---:|",
    ])

    for severity in reversed(SEVERITIES):
        lines.append(ENGINE.table_row([
            severity,
            summary["added_by_severity"][severity],
            summary["removed_by_severity"][severity],
            summary["candidate_only_by_severity"][severity],
            summary["ambiguous_candidate_by_severity"][severity],
        ]))

    lines.extend([
        "",
        "## Image comparisons",
        "",
        "| Repository | Status | Added | Removed | Changed | Ambiguous groups |",
        "|---|---|---:|---:|---:|---:|",
    ])

    for entry in result["entries"]:
        if entry["status"] == "unchanged":
            continue

        delta = entry["delta"]

        if delta is None:
            values = ["-", "-", "-", "-"]
        else:
            metrics = delta["summary"]

            values = [
                metrics["added"],
                metrics["removed"],
                metrics["changed"],
                metrics["ambiguous_groups"],
            ]

        lines.append(ENGINE.table_row([
            entry["repository"],
            entry["status"],
            *values,
        ]))

    lines.extend([
        "",
        "## Candidate-only scans",
        "",
        "| Image | Findings | HIGH | CRITICAL | Immutable |",
        "|---|---:|---:|---:|---|",
    ])

    for entry in result["entries"]:
        for report in entry["candidate_reports"]:
            lines.append(ENGINE.table_row([
                report["image"],
                report["total"],
                report["by_severity"]["HIGH"],
                report["by_severity"]["CRITICAL"],
                "yes" if report["immutable"] else "no",
            ]))

    lines.extend([
        "",
        "## Comparison limitations",
        "",
        (
            "- Unresolved changed references: "
            f"{summary['unresolved_changed']}"
        ),
        (
            "- Retained mutable references: "
            f"{summary['unresolved_retained']}"
        ),
        (
            "- Mutable scanned candidates: "
            f"{summary['mutable_candidate_images']}"
        ),
        (
            "- Ambiguous image entries: "
            f"{summary['image_statuses']['ambiguous']}"
        ),
        (
            "- Paired finding matching complete: "
            f"{summary['paired_matching_complete']}"
        ),
        (
            "- Changed image pairing complete: "
            f"{summary['changed_pairing_complete']}"
        ),
        "",
        "Candidate-only findings are not confirmed regressions.",
        "Removed findings are not necessarily confirmed fixes.",
        "Unscanned references are not confirmed vulnerability-free.",
        "Matching completeness does not guarantee scanner coverage.",
        "Full finding details are available in the JSON report.",
        "",
    ])

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    parser.add_argument(
        "plan",
        type=Path,
        help="Container image comparison plan",
    )

    parser.add_argument(
        "report_directory",
        type=Path,
        help="Directory containing Trivy JSON reports",
    )

    parser.add_argument(
        "--json-output",
        type=Path,
        required=True,
        help="Write aggregated machine-readable results",
    )

    parser.add_argument(
        "--markdown-output",
        type=Path,
        required=True,
        help="Write aggregated Markdown report",
    )

    args = parser.parse_args()

    plan = load_json(args.plan)

    result = aggregate(
        plan,
        args.report_directory,
    )

    markdown = markdown_report(result)

    args.json_output.write_text(
        json.dumps(result, indent=2) + "\n",
        encoding="utf-8",
    )

    args.markdown_output.write_text(
        markdown,
        encoding="utf-8",
    )

    print(markdown)

    # Findings and pairing uncertainty are handled by policy.
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)

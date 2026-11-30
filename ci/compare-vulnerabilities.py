#!/usr/bin/env python3
"""Compare vulnerability findings in two Trivy image reports."""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path


SCHEMA_VERSION = 2

SEVERITY_RANK = {
    "UNKNOWN": 0,
    "LOW": 1,
    "MEDIUM": 2,
    "HIGH": 3,
    "CRITICAL": 4,
}

CHANGE_FIELDS = (
    "severity",
    "installed_version",
    "fixed_version",
    "status",
    "path",
    "pkg_id",
    "purl",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def repository_name(image):
    """Remove image tag and digest."""

    reference = image.split("@", 1)[0]

    if ":" in reference.rsplit("/", 1)[-1]:
        reference = reference.rsplit(":", 1)[0]

    return reference


def load_report(path):
    """Load and validate a Trivy container image report."""

    with path.open(encoding="utf-8") as handle:
        report = json.load(handle)

    validate_report(report)

    return report


def validate_report(report):
    """Validate the supported report structure."""

    require(
        isinstance(report, dict),
        "Invalid Trivy report",
    )

    require(
        report.get("SchemaVersion") == 2,
        "Unsupported Trivy schema",
    )

    require(
        report.get("ArtifactType") == "container_image",
        "Expected container image report",
    )

    require(
        isinstance(report.get("ArtifactName"), str)
        and bool(report["ArtifactName"]),
        "Missing image reference",
    )

    require(
        isinstance(report.get("Results"), list)
        and bool(report["Results"]),
        "Missing scan results",
    )


def finding_key(result, vulnerability):
    """Group findings independently of installed versions."""

    result_class = result.get("Class", "")
    result_type = result.get("Type", "")

    target = (
        ""
        if result_class == "os-pkgs"
        else result.get("Target", "")
    )

    return (
        result_class,
        result_type,
        target,
        vulnerability["VulnerabilityID"],
        vulnerability["PkgName"],
    )


def canonical(finding):
    """Generate a deterministic representation."""

    return json.dumps(
        finding,
        sort_keys=True,
        separators=(",", ":"),
    )


def extract_findings(report):
    """Normalize findings while preserving installations."""

    groups = defaultdict(dict)
    raw_count = 0

    for result in report["Results"]:
        require(
            isinstance(result, dict),
            "Invalid result object",
        )

        vulnerabilities = result.get("Vulnerabilities")

        if vulnerabilities is None:
            vulnerabilities = []

        require(
            isinstance(vulnerabilities, list),
            "Invalid vulnerabilities collection",
        )

        for vulnerability in vulnerabilities:
            require(
                isinstance(vulnerability, dict),
                "Invalid vulnerability object",
            )

            severity = vulnerability.get(
                "Severity",
                "UNKNOWN",
            )

            require(
                severity in SEVERITY_RANK,
                f"Unknown severity: {severity}",
            )

            for field in ("VulnerabilityID", "PkgName"):
                require(
                    isinstance(vulnerability.get(field), str)
                    and bool(vulnerability[field]),
                    f"Missing vulnerability field: {field}",
                )

            key = finding_key(result, vulnerability)

            identifier = (
                vulnerability.get("PkgIdentifier") or {}
            )

            require(
                isinstance(identifier, dict),
                "Invalid package identifier",
            )

            finding = {
                "id": vulnerability["VulnerabilityID"],
                "package": vulnerability["PkgName"],
                "class": key[0],
                "type": key[1],
                "target": key[2],
                "severity": severity,
                "installed_version": (
                    vulnerability.get("InstalledVersion") or ""
                ),
                "fixed_version": (
                    vulnerability.get("FixedVersion") or ""
                ),
                "status": vulnerability.get("Status") or "",
                "path": vulnerability.get("PkgPath") or "",
                "pkg_id": vulnerability.get("PkgID") or "",
                "purl": identifier.get("PURL") or "",
                "uid": identifier.get("UID") or "",
            }

            require(
                all(
                    isinstance(value, str)
                    for value in finding.values()
                ),
                f"Invalid finding fields: {key}",
            )

            raw_count += 1

            # Deduplicate only fully identical normalized findings.
            # Different installation paths remain separate.
            groups[key][canonical(finding)] = finding

    normalized = {
        key: [
            findings[item]
            for item in sorted(findings)
        ]
        for key, findings in groups.items()
    }

    unique_count = sum(
        len(items)
        for items in normalized.values()
    )

    return normalized, raw_count, raw_count - unique_count


def severity_counts(findings):
    """Count findings by severity."""

    counts = {
        severity: 0
        for severity in SEVERITY_RANK
    }

    for finding in findings:
        counts[finding["severity"]] += 1

    return counts


def flatten(groups):
    """Return all findings in deterministic order."""

    return [
        finding
        for key in sorted(groups)
        for finding in groups[key]
    ]


def match_group(baseline, candidate):
    """Match installations using conservative identity rules."""

    before = list(baseline)
    after = list(candidate)
    matched = []

    # First match fully identical findings.
    remaining = []

    for old in before:
        if old in after:
            index = after.index(old)
            new = after.pop(index)

            matched.append((old, new, "exact"))
        else:
            remaining.append(old)

    before = remaining

    # Match unique installation paths.
    before_paths = defaultdict(list)
    after_paths = defaultdict(list)

    for finding in before:
        if finding["path"]:
            before_paths[finding["path"]].append(finding)

    for finding in after:
        if finding["path"]:
            after_paths[finding["path"]].append(finding)

    common_paths = (
        set(before_paths)
        & set(after_paths)
    )

    for path in sorted(common_paths):
        old_items = before_paths[path]
        new_items = after_paths[path]

        if len(old_items) != 1 or len(new_items) != 1:
            continue

        old = old_items[0]
        new = new_items[0]

        matched.append((old, new, "location"))

        before.remove(old)
        after.remove(new)

    # Allow a unique fallback only when paths do not conflict.
    if len(before) == 1 and len(after) == 1:
        old = before[0]
        new = after[0]

        conflicting_paths = (
            bool(old["path"])
            and bool(new["path"])
            and old["path"] != new["path"]
        )

        if not conflicting_paths:
            matched.append(
                (old, new, "unique_remaining")
            )

            before.clear()
            after.clear()

    # Unmatched findings on both sides cannot be linked reliably.
    if before and after:
        ambiguous = {
            "baseline": before,
            "candidate": after,
            "reason": (
                "No reliable installation-level match"
            ),
        }

        return matched, [], [], ambiguous

    return matched, after, before, None


def compare(baseline, candidate):
    """Calculate vulnerability changes between image reports."""

    validate_report(baseline)
    validate_report(candidate)

    baseline_image = baseline["ArtifactName"]
    candidate_image = candidate["ArtifactName"]

    require(
        repository_name(baseline_image)
        == repository_name(candidate_image),
        "Cannot compare unrelated image repositories",
    )

    before, before_raw, before_duplicates = (
        extract_findings(baseline)
    )

    after, after_raw, after_duplicates = (
        extract_findings(candidate)
    )

    added = []
    removed = []
    unchanged = []
    changed = []
    ambiguous = []

    all_keys = set(before) | set(after)

    for key in sorted(all_keys):
        matches, new, old, uncertain = match_group(
            before.get(key, []),
            after.get(key, []),
        )

        added.extend(new)
        removed.extend(old)

        if uncertain is not None:
            ambiguous.append({
                "class": key[0],
                "type": key[1],
                "target": key[2],
                "id": key[3],
                "package": key[4],
                **uncertain,
            })

        for previous, current, method in matches:
            changes = {
                field: {
                    "before": previous[field],
                    "after": current[field],
                }
                for field in CHANGE_FIELDS
                if previous[field] != current[field]
            }

            if not changes:
                unchanged.append(current)
                continue

            changed.append({
                "finding": current,
                "previous": previous,
                "matching_method": method,
                "changes": changes,
                "severity_increased": (
                    SEVERITY_RANK[current["severity"]]
                    > SEVERITY_RANK[previous["severity"]]
                ),
            })

    baseline_findings = flatten(before)
    candidate_findings = flatten(after)

    ambiguous_baseline = [
        finding
        for group in ambiguous
        for finding in group["baseline"]
    ]

    ambiguous_candidate = [
        finding
        for group in ambiguous
        for finding in group["candidate"]
    ]

    # Ensure that no finding disappears during matching.
    require(
        len(baseline_findings)
        == len(removed)
        + len(unchanged)
        + len(changed)
        + len(ambiguous_baseline),
        "Baseline finding accounting mismatch",
    )

    require(
        len(candidate_findings)
        == len(added)
        + len(unchanged)
        + len(changed)
        + len(ambiguous_candidate),
        "Candidate finding accounting mismatch",
    )

    return {
        "schema_version": SCHEMA_VERSION,
        "baseline_image": baseline_image,
        "candidate_image": candidate_image,
        "summary": {
            "baseline": len(baseline_findings),
            "candidate": len(candidate_findings),
            "baseline_raw": before_raw,
            "candidate_raw": after_raw,
            "baseline_duplicates": before_duplicates,
            "candidate_duplicates": after_duplicates,
            "added": len(added),
            "removed": len(removed),
            "unchanged": len(unchanged),
            "changed": len(changed),
            "ambiguous_groups": len(ambiguous),
            "ambiguous_baseline": len(ambiguous_baseline),
            "ambiguous_candidate": len(ambiguous_candidate),
            "comparison_complete": not ambiguous,
            "severity_increased": sum(
                item["severity_increased"]
                for item in changed
            ),
            "added_by_severity": severity_counts(added),
            "removed_by_severity": severity_counts(removed),
            "baseline_by_severity": severity_counts(
                baseline_findings
            ),
            "candidate_by_severity": severity_counts(
                candidate_findings
            ),
            "ambiguous_baseline_by_severity": severity_counts(
                ambiguous_baseline
            ),
            "ambiguous_candidate_by_severity": severity_counts(
                ambiguous_candidate
            ),
        },
        "added": added,
        "removed": removed,
        "unchanged": unchanged,
        "changed": changed,
        "ambiguous": ambiguous,
    }


def markdown_escape(value):
    """Escape values used in Markdown table cells."""

    return (
        str(value)
        .replace("\\", "\\\\")
        .replace("|", "\\|")
        .replace("\n", " ")
        .replace("\r", " ")
        .replace("`", "'")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def table_row(values):
    """Format a Markdown table row."""

    return (
        "| "
        + " | ".join(
            markdown_escape(value)
            for value in values
        )
        + " |"
    )


def markdown_report(delta):
    """Generate a human-readable vulnerability delta report."""

    summary = delta["summary"]

    lines = [
        "# Vulnerability delta analysis",
        "",
        f"Baseline: {markdown_escape(delta['baseline_image'])}",
        f"Candidate: {markdown_escape(delta['candidate_image'])}",
        "",
        "## Summary",
        "",
        "| Metric | Findings |",
        "|---|---:|",
    ]

    metrics = (
        ("Baseline", "baseline"),
        ("Candidate", "candidate"),
        ("Baseline raw", "baseline_raw"),
        ("Candidate raw", "candidate_raw"),
        ("Baseline duplicates", "baseline_duplicates"),
        ("Candidate duplicates", "candidate_duplicates"),
        ("Added", "added"),
        ("Removed", "removed"),
        ("Unchanged", "unchanged"),
        ("Changed", "changed"),
        ("Severity increased", "severity_increased"),
        ("Ambiguous groups", "ambiguous_groups"),
        ("Ambiguous baseline", "ambiguous_baseline"),
        ("Ambiguous candidate", "ambiguous_candidate"),
    )

    for label, key in metrics:
        lines.append(
            table_row([label, summary[key]])
        )

    lines.extend([
        "",
        "Comparison complete: "
        + (
            "yes"
            if summary["comparison_complete"]
            else "no"
        ),
        "",
        "## Severity changes",
        "",
        "| Severity | Baseline | Candidate | Added | Removed |",
        "|---|---:|---:|---:|---:|",
    ])

    for severity in reversed(SEVERITY_RANK):
        lines.append(table_row([
            severity,
            summary["baseline_by_severity"][severity],
            summary["candidate_by_severity"][severity],
            summary["added_by_severity"][severity],
            summary["removed_by_severity"][severity],
        ]))

    for title, findings in (
        ("Added findings", delta["added"]),
        ("Removed findings", delta["removed"]),
    ):
        lines.extend(["", f"## {title}", ""])

        if not findings:
            lines.append("None.")
            continue

        lines.extend([
            "| Vulnerability | Package | Severity | Installed | Fix | Path |",
            "|---|---|---|---|---|---|",
        ])

        ordered = sorted(
            findings,
            key=lambda item: (
                -SEVERITY_RANK[item["severity"]],
                item["id"],
                item["package"],
                item["path"],
            ),
        )

        for finding in ordered:
            lines.append(table_row([
                finding["id"],
                finding["package"],
                finding["severity"],
                finding["installed_version"],
                finding["fixed_version"] or "-",
                finding["path"] or "-",
            ]))

    lines.extend(["", "## Changed findings", ""])

    if not delta["changed"]:
        lines.append("None.")
    else:
        lines.extend([
            "| Vulnerability | Package | Match | Field | Before | After |",
            "|---|---|---|---|---|---|",
        ])

        for item in delta["changed"]:
            finding = item["finding"]

            for field, change in item["changes"].items():
                lines.append(table_row([
                    finding["id"],
                    finding["package"],
                    item["matching_method"],
                    field,
                    change["before"] or "-",
                    change["after"] or "-",
                ]))

    lines.extend(["", "## Ambiguous findings", ""])

    if not delta["ambiguous"]:
        lines.append("None.")
    else:
        lines.extend([
            "These findings require further review.",
            "",
            "| Vulnerability | Package | Side | Severity | Installed | Path |",
            "|---|---|---|---|---|---|",
        ])

        for group in delta["ambiguous"]:
            for side in ("baseline", "candidate"):
                for finding in group[side]:
                    lines.append(table_row([
                        group["id"],
                        group["package"],
                        side,
                        finding["severity"],
                        finding["installed_version"],
                        finding["path"] or "-",
                    ]))

    lines.extend([
        "",
        "## Notes",
        "",
        "Removed findings are not necessarily confirmed fixes.",
        "Ambiguous findings must not be treated as safe.",
        "Results depend on scan scope and vulnerability database.",
        "Identical normalized findings are deduplicated.",
        "",
    ])

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    parser.add_argument(
        "baseline",
        type=Path,
        help="Baseline Trivy JSON report",
    )

    parser.add_argument(
        "candidate",
        type=Path,
        help="Candidate Trivy JSON report",
    )

    parser.add_argument(
        "--json-output",
        type=Path,
        help="Write machine-readable delta results",
    )

    parser.add_argument(
        "--markdown-output",
        type=Path,
        help="Write Markdown delta report",
    )

    args = parser.parse_args()

    baseline = load_report(args.baseline)
    candidate = load_report(args.candidate)

    delta = compare(baseline, candidate)
    markdown = markdown_report(delta)

    if args.json_output:
        args.json_output.write_text(
            json.dumps(delta, indent=2) + "\n",
            encoding="utf-8",
        )

    if args.markdown_output:
        args.markdown_output.write_text(
            markdown,
            encoding="utf-8",
        )

    print(markdown)

    # Security policy enforcement is handled separately.
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(
            f"ERROR: {error}",
            file=sys.stderr,
        )
        sys.exit(1)
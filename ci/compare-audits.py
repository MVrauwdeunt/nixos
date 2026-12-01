#!/usr/bin/env python3
"""Compare complete historical Trivy audits without rescanning images."""

import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from audit_common import ENGINE, load_audit, require


def compare_audits(baseline, candidate):
    before_meta, before = load_audit(baseline)
    after_meta, after = load_audit(candidate)

    require(
        datetime.fromisoformat(before_meta["started_at"])
        < datetime.fromisoformat(after_meta["started_at"]),
        "Baseline must precede candidate",
    )

    entries = []
    totals = Counter()

    keys_before = set(before)
    keys_after = set(after)

    def compare_pair(old, new, status):
        delta = ENGINE.compare(
            before[old]["report"],
            after[new]["report"],
        )

        summary = delta["summary"]

        totals["compared_pairs"] += 1
        totals[status] += 1

        for key in (
            "added",
            "removed",
            "changed",
            "unchanged",
            "severity_increased",
            "ambiguous_groups",
        ):
            totals[key] += summary[key]

        entries.append({
            "status": status,
            "repository": old[0],
            "baseline_references": before[old]["references"],
            "candidate_references": after[new]["references"],
            "delta": delta,
        })

    # Match identical immutable images first.
    for key in sorted(keys_before & keys_after):
        compare_pair(key, key, "same_digest")

    remaining_before = keys_before - keys_after
    remaining_after = keys_after - keys_before

    repositories = {
        key[0]
        for key in remaining_before | remaining_after
    }

    # Compare remaining images only when pairing is unambiguous.
    for name in sorted(repositories):
        old = sorted(
            key for key in remaining_before
            if key[0] == name
        )

        new = sorted(
            key for key in remaining_after
            if key[0] == name
        )

        if len(old) == len(new) == 1:
            compare_pair(
                old[0],
                new[0],
                "possible_update",
            )

        else:
            if old and new:
                status = "ambiguous"
            elif old:
                status = "removed_image"
            else:
                status = "added_image"

            totals[status] += len(old) + len(new)

            entries.append({
                "status": status,
                "repository": name,
                "baseline_references": [
                    ref
                    for key in old
                    for ref in before[key]["references"]
                ],
                "candidate_references": [
                    ref
                    for key in new
                    for ref in after[key]["references"]
                ],
            })

    for key in (
        "compared_pairs",
        "same_digest",
        "possible_update",
        "added",
        "removed",
        "changed",
        "unchanged",
        "severity_increased",
        "ambiguous_groups",
        "ambiguous",
        "removed_image",
        "added_image",
    ):
        totals.setdefault(key, 0)

    return {
        "schema_version": 1,
        "baseline": before_meta,
        "candidate": after_meta,
        "baseline_unique_images": len(before),
        "candidate_unique_images": len(after),
        "baseline_aliases": (
            before_meta["images_selected"] - len(before)
        ),
        "candidate_aliases": (
            after_meta["images_selected"] - len(after)
        ),
        "comparison_complete": not (
            totals["ambiguous"]
            or totals["ambiguous_groups"]
        ),
        "summary": dict(totals),
        "entries": entries,
    }


def markdown(result):
    lines = [
        "# Historical vulnerability delta",
        "",
        f"Audit {result['baseline']['run_id']} "
        f"→ {result['candidate']['run_id']}",
        "",
        f"Comparison complete: {result['comparison_complete']}",
        "",
        "Finding counts cover paired images only. "
        "Image removals are not vulnerability fixes.",
        "",
        "| Metric | Count |",
        "|---|---:|",
    ]

    lines.extend(
        ENGINE.table_row((key, value))
        for key, value in result["summary"].items()
    )

    lines.extend([
        "",
        "| Repository | Status | Added | Removed | Changed |",
        "|---|---|---:|---:|---:|",
    ])

    for entry in result["entries"]:
        summary = entry.get("delta", {}).get("summary", {})

        lines.append(
            ENGINE.table_row((
                entry["repository"],
                entry["status"],
                summary.get("added", "-"),
                summary.get("removed", "-"),
                summary.get("changed", "-"),
            ))
        )

    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)

    args = parser.parse_args()

    result = compare_audits(
        args.baseline,
        args.candidate,
    )

    args.output.mkdir(
        parents=True,
        exist_ok=True,
    )

    (args.output / "delta.json").write_text(
        json.dumps(result, indent=2) + "\n"
    )

    (args.output / "delta.md").write_text(
        markdown(result)
    )

    print(markdown(result))

    return 0 if result["comparison_complete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())

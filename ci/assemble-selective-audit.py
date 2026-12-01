#!/usr/bin/env python3
"""Assemble and validate a complete selective security audit."""

import argparse
import json
import shutil
import tempfile
from pathlib import Path

from audit_common import REPORTS, ENGINE, require


def read_files(directory, suffix):
    return {
        path.name: path
        for path in directory.glob("*" + suffix)
        if path.is_file() and not path.is_symlink()
    }


def collect_files(expected, reused, fresh):
    overlap = reused.keys() & fresh.keys()
    actual = reused.keys() | fresh.keys()

    require(not overlap, f"Duplicate files: {sorted(overlap)}")
    require(
        actual == expected,
        f"Inventory mismatch: "
        f"missing={sorted(expected - actual)}, "
        f"unexpected={sorted(actual - expected)}",
    )

    return {**reused, **fresh}


def validate_files(entries, reports, sboms):
    for entry in entries:
        image = entry["image"]
        image_id = REPORTS.image_id(image)

        require(
            image_id == entry["image_id"],
            f"Invalid image ID: {image}",
        )

        report = json.loads(
            reports[f"{image_id}.json"].read_text()
        )

        bom = json.loads(
            sboms[f"{image_id}.cdx.json"].read_text()
        )

        ENGINE.validate_report(report)
        ENGINE.extract_findings(report)

        require(
            report["ArtifactName"] == image,
            f"Report identity mismatch: {image}",
        )

        require(
            bom["bomFormat"] == "CycloneDX"
            and bom["specVersion"] == "1.7"
            and bom["metadata"]["component"]["name"] == image,
            f"SBOM identity mismatch: {image}",
        )


def write_summaries(entries, destination):
    report_lines = [
        "# Container vulnerability scan",
        "",
        "| Image | HIGH | CRITICAL | Scan status |",
        "|---|---:|---:|---|",
    ]

    sbom_lines = [
        "# CycloneDX SBOM generation",
        "",
        "| Image | Components | SBOM status |",
        "|---|---:|---|",
    ]

    high_total = 0
    critical_total = 0
    component_total = 0

    for entry in entries:
        image = entry["image"]
        image_id = entry["image_id"]

        report = json.loads(
            (destination / "reports" /
             f"{image_id}.json").read_text()
        )

        bom = json.loads(
            (destination / "sbom" /
             f"{image_id}.cdx.json").read_text()
        )

        high = 0
        critical = 0

        for result in report.get("Results", []):
            for vuln in result.get("Vulnerabilities") or []:
                high += vuln.get("Severity") == "HIGH"
                critical += vuln.get("Severity") == "CRITICAL"

        components = len(bom.get("components", []))

        high_total += high
        critical_total += critical
        component_total += components

        report_lines.append(
            f"| `{image}` | {high} | {critical} | PASS |"
        )

        sbom_lines.append(
            f"| `{image}` | {components} | PASS |"
        )

    report_lines.extend([
        "",
        "## Summary",
        "",
        f"- Images selected: {len(entries)}",
        f"- Successful scans: {len(entries)}",
        "- Failed scans: 0",
        f"- HIGH findings: {high_total}",
        f"- CRITICAL findings: {critical_total}",
    ])

    sbom_lines.extend([
        "",
        "## Summary",
        "",
        f"- Reports selected: {len(entries)}",
        f"- Successful conversions: {len(entries)}",
        "- Failed conversions: 0",
        f"- Components detected: {component_total}",
    ])

    (destination / "reports" / "summary.md").write_text(
        "\n".join(report_lines) + "\n"
    )

    (destination / "sbom" / "summary.md").write_text(
        "\n".join(sbom_lines) + "\n"
    )


def assemble(plan, reused, fresh_reports, fresh_sboms, output):
    entries = plan["entries"]

    require(bool(entries), "Empty scan plan")

    images = [entry["image"] for entry in entries]
    ids = [entry["image_id"] for entry in entries]

    require(
        len(images) == len(set(images)),
        "Duplicate image references",
    )

    require(
        len(ids) == len(set(ids)),
        "Duplicate image IDs",
    )

    reused_reports = read_files(
        reused / "reports", ".json"
    )

    reused_sboms = read_files(
        reused / "sbom", ".cdx.json"
    )

    new_reports = read_files(fresh_reports, ".json")
    new_sboms = read_files(fresh_sboms, ".cdx.json")

    # Each image must have both a report and a SBOM
    # originating from the same scan method.
    for reports, sboms in (
        (reused_reports, reused_sboms),
        (new_reports, new_sboms),
    ):
        require(
            {name.removesuffix(".json") for name in reports}
            ==
            {name.removesuffix(".cdx.json") for name in sboms},
            "Report/SBOM inventory mismatch",
        )

    reports = collect_files(
        {image_id + ".json" for image_id in ids},
        reused_reports,
        new_reports,
    )

    sboms = collect_files(
        {image_id + ".cdx.json" for image_id in ids},
        reused_sboms,
        new_sboms,
    )

    validate_files(entries, reports, sboms)

    require(
        not output.exists(),
        "Output directory already exists",
    )

    output.parent.mkdir(parents=True, exist_ok=True)

    # Publish only a completely assembled inventory.
    with tempfile.TemporaryDirectory(
        dir=output.parent,
        prefix=".selective-audit-",
    ) as temporary:
        staged = Path(temporary) / "artifact"

        (staged / "reports").mkdir(parents=True)
        (staged / "sbom").mkdir()

        for name, source in reports.items():
            shutil.copyfile(source, staged / "reports" / name)

        for name, source in sboms.items():
            shutil.copyfile(source, staged / "sbom" / name)

        (staged / "images.txt").write_text(
            "".join(image + "\n" for image in sorted(images))
        )

        write_summaries(entries, staged)

        staged.rename(output)

    result = {
        "images_selected": len(entries),
        "reports_generated": len(reports),
        "sboms_generated": len(sboms),
        "reused_sboms": len(reused_sboms),
        "new_sboms": len(new_sboms),
    }

    print(json.dumps(result, indent=2))

    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("reused", type=Path)
    parser.add_argument("fresh_reports", type=Path)
    parser.add_argument("fresh_sboms", type=Path)
    parser.add_argument("output", type=Path)

    args = parser.parse_args()

    assemble(
        json.loads(args.plan.read_text()),
        args.reused,
        args.fresh_reports,
        args.fresh_sboms,
        args.output,
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

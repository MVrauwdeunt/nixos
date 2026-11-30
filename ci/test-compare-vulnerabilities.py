#!/usr/bin/env python3
"""Unit tests for vulnerability delta analysis."""

import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).with_name(
    "compare-vulnerabilities.py"
)

SPEC = importlib.util.spec_from_file_location(
    "compare_vulnerabilities",
    SCRIPT,
)

delta = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(delta)


def vulnerability(
    vulnerability_id,
    package,
    severity="HIGH",
    installed="1.0",
    fixed="2.0",
    path="",
    pkg_id="",
):
    """Create a synthetic Trivy vulnerability finding."""

    return {
        "VulnerabilityID": vulnerability_id,
        "PkgName": package,
        "Severity": severity,
        "InstalledVersion": installed,
        "FixedVersion": fixed,
        "Status": "fixed" if fixed else "affected",
        "PkgPath": path,
        "PkgID": pkg_id,
    }


def report(
    tag,
    vulnerabilities,
    result_class="os-pkgs",
    result_type="debian",
    target=None,
):
    """Create a synthetic Trivy image report."""

    image = f"docker.io/library/test:{tag}"

    return {
        "SchemaVersion": 2,
        "ArtifactName": image,
        "ArtifactType": "container_image",
        "Results": [
            {
                "Target": (
                    target
                    if target is not None
                    else f"{image} (debian 13.0)"
                ),
                "Class": result_class,
                "Type": result_type,
                "Vulnerabilities": vulnerabilities,
            }
        ],
    }


def node_report(tag, vulnerabilities):
    """Create a Node.js vulnerability report."""

    return report(
        tag,
        vulnerabilities,
        result_class="lang-pkgs",
        result_type="node-pkg",
        target="Node.js",
    )


class VulnerabilityDeltaTests(unittest.TestCase):

    def test_identical_findings(self):
        finding = vulnerability(
            "CVE-TEST-001",
            "openssl",
        )

        result = delta.compare(
            report("1", [finding]),
            report("2", [finding]),
        )

        self.assertEqual(result["summary"]["added"], 0)
        self.assertEqual(result["summary"]["removed"], 0)
        self.assertEqual(result["summary"]["unchanged"], 1)

    def test_added_critical(self):
        finding = vulnerability(
            "CVE-TEST-002",
            "curl",
            severity="CRITICAL",
        )

        result = delta.compare(
            report("1", []),
            report("2", [finding]),
        )

        self.assertEqual(result["summary"]["added"], 1)

        self.assertEqual(
            result["summary"]["added_by_severity"]["CRITICAL"],
            1,
        )

    def test_removed_finding(self):
        finding = vulnerability(
            "CVE-TEST-003",
            "zlib",
        )

        result = delta.compare(
            report("1", [finding]),
            report("2", []),
        )

        self.assertEqual(result["summary"]["removed"], 1)
        self.assertEqual(result["summary"]["added"], 0)

    def test_package_version_change(self):
        old = vulnerability(
            "CVE-TEST-004",
            "openssl",
            installed="1.0",
        )

        new = vulnerability(
            "CVE-TEST-004",
            "openssl",
            installed="1.1",
        )

        result = delta.compare(
            report("1", [old]),
            report("2", [new]),
        )

        self.assertEqual(result["summary"]["changed"], 1)
        self.assertEqual(result["summary"]["added"], 0)
        self.assertEqual(result["summary"]["removed"], 0)

    def test_severity_increase(self):
        old = vulnerability(
            "CVE-TEST-005",
            "curl",
            severity="HIGH",
        )

        new = vulnerability(
            "CVE-TEST-005",
            "curl",
            severity="CRITICAL",
        )

        result = delta.compare(
            report("1", [old]),
            report("2", [new]),
        )

        self.assertEqual(
            result["summary"]["severity_increased"],
            1,
        )

    def test_fix_becomes_available(self):
        old = vulnerability(
            "CVE-TEST-006",
            "openssl",
            fixed="",
        )

        new = vulnerability(
            "CVE-TEST-006",
            "openssl",
            fixed="2.0",
        )

        result = delta.compare(
            report("1", [old]),
            report("2", [new]),
        )

        self.assertIn(
            "fixed_version",
            result["changed"][0]["changes"],
        )

    def test_same_cve_different_packages(self):
        old = vulnerability(
            "CVE-TEST-007",
            "package-a",
        )

        new = vulnerability(
            "CVE-TEST-007",
            "package-b",
        )

        result = delta.compare(
            report("1", [old]),
            report("2", [new]),
        )

        self.assertEqual(result["summary"]["added"], 1)
        self.assertEqual(result["summary"]["removed"], 1)

    def test_empty_reports(self):
        result = delta.compare(
            report("1", []),
            report("2", []),
        )

        self.assertEqual(result["summary"]["baseline"], 0)
        self.assertEqual(result["summary"]["candidate"], 0)

    def test_unrelated_images_rejected(self):
        baseline = report("1", [])
        candidate = report("2", [])

        candidate["ArtifactName"] = (
            "docker.io/library/unrelated:2"
        )

        with self.assertRaises(ValueError):
            delta.compare(baseline, candidate)

    def test_duplicate_findings(self):
        finding = vulnerability(
            "CVE-TEST-008",
            "curl",
        )

        result = delta.compare(
            report("1", [finding, finding]),
            report("2", [finding]),
        )

        self.assertEqual(result["summary"]["baseline"], 1)
        self.assertEqual(result["summary"]["baseline_raw"], 2)

        self.assertEqual(
            result["summary"]["baseline_duplicates"],
            1,
        )

        self.assertEqual(result["summary"]["unchanged"], 1)

    def test_multiple_versions_without_paths(self):
        first = vulnerability(
            "CVE-TEST-009",
            "curl",
            installed="1.0",
        )

        second = vulnerability(
            "CVE-TEST-009",
            "curl",
            installed="1.1",
        )

        result = delta.compare(
            report("1", [first, second]),
            report("2", []),
        )

        self.assertEqual(result["summary"]["baseline"], 2)
        self.assertEqual(result["summary"]["removed"], 2)

    def test_digest_reference(self):
        image = (
            "registry.example.com:5000/test:latest"
            "@sha256:" + "a" * 64
        )

        self.assertEqual(
            delta.repository_name(image),
            "registry.example.com:5000/test",
        )

    def test_markdown_output(self):
        finding = vulnerability(
            "CVE-TEST-010",
            "curl",
            severity="CRITICAL",
        )

        result = delta.compare(
            report("1", []),
            report("2", [finding]),
        )

        markdown = delta.markdown_report(result)

        self.assertIn("CVE-TEST-010", markdown)
        self.assertIn("CRITICAL", markdown)

    def test_multiple_installed_versions(self):
        findings = [
            vulnerability(
                "CVE-TEST-011",
                "brace-expansion",
                installed="2.0.2",
                path="/pnpm/brace-expansion/package.json",
            ),
            vulnerability(
                "CVE-TEST-011",
                "brace-expansion",
                installed="5.0.4",
                path="/npm/brace-expansion/package.json",
            ),
            vulnerability(
                "CVE-TEST-011",
                "brace-expansion",
                installed="5.0.5",
                path="/renovate/brace-expansion/package.json",
            ),
        ]

        result = delta.compare(
            node_report("1", findings),
            node_report("2", findings),
        )

        self.assertEqual(result["summary"]["baseline"], 3)
        self.assertEqual(result["summary"]["unchanged"], 3)
        self.assertEqual(
            result["summary"]["ambiguous_groups"],
            0,
        )

    def test_same_version_different_paths(self):
        findings = [
            vulnerability(
                "CVE-TEST-012",
                "picomatch",
                installed="4.0.3",
                path="/npm/picomatch/package.json",
            ),
            vulnerability(
                "CVE-TEST-012",
                "picomatch",
                installed="4.0.3",
                path="/pnpm/picomatch/package.json",
            ),
        ]

        result = delta.compare(
            node_report("1", findings),
            node_report("2", findings),
        )

        self.assertEqual(result["summary"]["baseline"], 2)
        self.assertEqual(result["summary"]["unchanged"], 2)
        self.assertEqual(
            result["summary"]["baseline_duplicates"],
            0,
        )

    def test_update_at_same_location(self):
        old = vulnerability(
            "CVE-TEST-013",
            "brace-expansion",
            installed="5.0.4",
            path="/npm/brace-expansion/package.json",
        )

        new = vulnerability(
            "CVE-TEST-013",
            "brace-expansion",
            installed="5.0.5",
            path="/npm/brace-expansion/package.json",
        )

        retained = vulnerability(
            "CVE-TEST-013",
            "brace-expansion",
            installed="2.0.2",
            path="/pnpm/brace-expansion/package.json",
        )

        result = delta.compare(
            node_report("1", [old, retained]),
            node_report("2", [new, retained]),
        )

        self.assertEqual(result["summary"]["changed"], 1)
        self.assertEqual(result["summary"]["unchanged"], 1)
        self.assertEqual(result["summary"]["added"], 0)
        self.assertEqual(result["summary"]["removed"], 0)

        self.assertEqual(
            result["changed"][0]["matching_method"],
            "location",
        )

    def test_additional_installation(self):
        retained = vulnerability(
            "CVE-TEST-014",
            "picomatch",
            path="/npm/picomatch/package.json",
        )

        added = vulnerability(
            "CVE-TEST-014",
            "picomatch",
            path="/pnpm/picomatch/package.json",
        )

        result = delta.compare(
            node_report("1", [retained]),
            node_report("2", [retained, added]),
        )

        self.assertEqual(result["summary"]["unchanged"], 1)
        self.assertEqual(result["summary"]["added"], 1)

    def test_removed_installation(self):
        retained = vulnerability(
            "CVE-TEST-015",
            "picomatch",
            path="/npm/picomatch/package.json",
        )

        removed = vulnerability(
            "CVE-TEST-015",
            "picomatch",
            path="/pnpm/picomatch/package.json",
        )

        result = delta.compare(
            node_report("1", [retained, removed]),
            node_report("2", [retained]),
        )

        self.assertEqual(result["summary"]["unchanged"], 1)
        self.assertEqual(result["summary"]["removed"], 1)

    def test_changed_paths_are_ambiguous(self):
        old = vulnerability(
            "CVE-TEST-016",
            "brace-expansion",
            installed="5.0.4",
            path="/.pnpm/brace-expansion@5.0.4/package.json",
        )

        new = vulnerability(
            "CVE-TEST-016",
            "brace-expansion",
            installed="5.0.5",
            path="/.pnpm/brace-expansion@5.0.5/package.json",
        )

        result = delta.compare(
            node_report("1", [old]),
            node_report("2", [new]),
        )

        self.assertEqual(
            result["summary"]["ambiguous_groups"],
            1,
        )

        self.assertFalse(
            result["summary"]["comparison_complete"]
        )

        self.assertEqual(result["summary"]["added"], 0)
        self.assertEqual(result["summary"]["removed"], 0)

    def test_multiple_unmatched_installations(self):
        before = [
            vulnerability(
                "CVE-TEST-017",
                "package-a",
                installed="1.0",
            ),
            vulnerability(
                "CVE-TEST-017",
                "package-a",
                installed="2.0",
            ),
        ]

        after = [
            vulnerability(
                "CVE-TEST-017",
                "package-a",
                installed="1.1",
            ),
            vulnerability(
                "CVE-TEST-017",
                "package-a",
                installed="2.1",
            ),
        ]

        result = delta.compare(
            report("1", before),
            report("2", after),
        )

        self.assertEqual(
            result["summary"]["ambiguous_groups"],
            1,
        )

        self.assertEqual(
            result["summary"]["ambiguous_baseline"],
            2,
        )

        self.assertEqual(
            result["summary"]["ambiguous_candidate"],
            2,
        )

    def test_ambiguous_critical_is_preserved(self):
        old = vulnerability(
            "CVE-TEST-018",
            "package-a",
            path="/old/package.json",
        )

        new = vulnerability(
            "CVE-TEST-018",
            "package-a",
            severity="CRITICAL",
            path="/new/package.json",
        )

        result = delta.compare(
            node_report("1", [old]),
            node_report("2", [new]),
        )

        self.assertEqual(
            result["summary"][
                "ambiguous_candidate_by_severity"
            ]["CRITICAL"],
            1,
        )

        self.assertFalse(
            result["summary"]["comparison_complete"]
        )

    def test_deterministic_matching(self):
        findings = [
            vulnerability(
                "CVE-TEST-019",
                "package-a",
                path="/first/package.json",
            ),
            vulnerability(
                "CVE-TEST-019",
                "package-a",
                path="/second/package.json",
            ),
        ]

        first = delta.compare(
            node_report("1", findings),
            node_report("2", findings),
        )

        second = delta.compare(
            node_report("1", list(reversed(findings))),
            node_report("2", findings),
        )

        self.assertEqual(first, second)

    def test_missing_results_rejected(self):
        baseline = report("1", [])
        baseline["Results"] = []

        with self.assertRaises(ValueError):
            delta.compare(
                baseline,
                report("2", []),
            )

    def test_python_installations(self):
        findings = [
            vulnerability(
                "CVE-TEST-020",
                "urllib3",
                installed="2.6.0",
                path="/venv-a/site-packages/urllib3",
            ),
            vulnerability(
                "CVE-TEST-020",
                "urllib3",
                installed="2.6.0",
                path="/venv-b/site-packages/urllib3",
            ),
        ]

        baseline = report(
            "1",
            findings,
            result_class="lang-pkgs",
            result_type="python-pkg",
            target="Python",
        )

        candidate = report(
            "2",
            findings,
            result_class="lang-pkgs",
            result_type="python-pkg",
            target="Python",
        )

        result = delta.compare(baseline, candidate)

        self.assertEqual(result["summary"]["baseline"], 2)
        self.assertEqual(result["summary"]["unchanged"], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
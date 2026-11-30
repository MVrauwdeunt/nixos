#!/usr/bin/env python3
"""Unit tests for aggregated container vulnerability comparisons."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


def load_module(name, filename):
    path = Path(__file__).with_name(filename)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ORCHESTRATOR = load_module(
    "orchestrator",
    "compare-image-reports.py",
)

PAIRING = load_module(
    "pairing",
    "pair-container-images.py",
)


def image(repository, digest):
    return (
        f"docker.io/example/{repository}:1.0"
        f"@sha256:{digest * 64}"
    )


OLD = image("app", "a")
NEW = image("app", "b")
OTHER = image("app", "c")
SECOND = image("second", "d")

FLOATING = "docker.io/example/app:latest"
FLOATING_NEW = "docker.io/example/app:stable"


def vulnerability(
    identifier="CVE-2026-0001",
    severity="HIGH",
    version="1.0",
    path="",
):
    return {
        "VulnerabilityID": identifier,
        "PkgName": "example-package",
        "InstalledVersion": version,
        "FixedVersion": "2.0",
        "Severity": severity,
        "Status": "fixed",
        "PkgPath": path,
    }


def report(reference, findings=None):
    return {
        "SchemaVersion": 2,
        "ArtifactType": "container_image",
        "ArtifactName": reference,
        "Results": [
            {
                "Target": "example",
                "Class": "os-pkgs",
                "Type": "alpine",
                "Vulnerabilities": (
                    findings if findings is not None else []
                ),
            }
        ],
    }


class OrchestratorTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.report_dir = Path(self.temp.name)

    def write_report(self, reference, findings=None):
        path = self.report_dir / (
            ORCHESTRATOR.image_id(reference) + ".json"
        )

        path.write_text(
            json.dumps(report(reference, findings)),
            encoding="utf-8",
        )

        return path

    def aggregate(self, baseline, candidate):
        plan = PAIRING.pair_images(
            baseline,
            candidate,
        )

        return ORCHESTRATOR.aggregate(
            plan,
            self.report_dir,
        )

    def test_identical_findings(self):
        self.write_report(OLD, [vulnerability()])
        self.write_report(NEW, [vulnerability()])

        result = self.aggregate([OLD], [NEW])
        summary = result["summary"]

        self.assertEqual(summary["compared_pairs"], 1)
        self.assertEqual(summary["images_scanned"], 2)
        self.assertEqual(summary["unchanged_findings"], 1)
        self.assertEqual(summary["added_findings"], 0)
        self.assertEqual(summary["removed_findings"], 0)
        self.assertTrue(summary["paired_matching_complete"])

    def test_added_critical_finding(self):
        self.write_report(OLD)

        self.write_report(
            NEW,
            [vulnerability(severity="CRITICAL")],
        )

        summary = self.aggregate(
            [OLD], [NEW]
        )["summary"]

        self.assertEqual(summary["added_findings"], 1)
        self.assertEqual(
            summary["added_by_severity"]["CRITICAL"], 1
        )

    def test_removed_finding(self):
        self.write_report(OLD, [vulnerability()])
        self.write_report(NEW)

        summary = self.aggregate(
            [OLD], [NEW]
        )["summary"]

        self.assertEqual(summary["removed_findings"], 1)
        self.assertEqual(
            summary["removed_by_severity"]["HIGH"], 1
        )

    def test_severity_increase(self):
        self.write_report(
            OLD,
            [vulnerability(severity="HIGH")],
        )

        self.write_report(
            NEW,
            [vulnerability(severity="CRITICAL")],
        )

        summary = self.aggregate(
            [OLD], [NEW]
        )["summary"]

        self.assertEqual(summary["severity_increased"], 1)
        self.assertEqual(summary["changed_findings"], 1)
        self.assertEqual(summary["added_findings"], 0)

    def test_new_image(self):
        self.write_report(
            NEW,
            [vulnerability(severity="CRITICAL")],
        )

        summary = self.aggregate([], [NEW])["summary"]

        self.assertEqual(summary["compared_pairs"], 0)
        self.assertEqual(summary["candidate_only_images"], 1)
        self.assertEqual(summary["candidate_only_findings"], 1)
        self.assertEqual(summary["added_findings"], 0)
        self.assertEqual(
            summary["candidate_only_by_severity"]["CRITICAL"], 1
        )

    def test_removed_image(self):
        summary = self.aggregate([OLD], [])["summary"]

        self.assertEqual(summary["image_statuses"]["removed"], 1)
        self.assertEqual(summary["images_scanned"], 0)
        self.assertEqual(summary["removed_findings"], 0)

    def test_unchanged_immutable_image(self):
        summary = self.aggregate([OLD], [OLD])["summary"]

        self.assertEqual(summary["image_statuses"]["unchanged"], 1)
        self.assertEqual(summary["images_scanned"], 0)

    def test_retained_mutable_image(self):
        summary = self.aggregate(
            [FLOATING], [FLOATING]
        )["summary"]

        self.assertEqual(summary["unresolved_retained"], 1)
        self.assertEqual(summary["unresolved_changed"], 0)
        self.assertEqual(summary["images_scanned"], 0)
        self.assertTrue(summary["changed_pairing_complete"])

    def test_changed_mutable_image(self):
        self.write_report(
            FLOATING_NEW,
            [vulnerability()],
        )

        summary = self.aggregate(
            [FLOATING], [FLOATING_NEW]
        )["summary"]

        self.assertEqual(summary["unresolved_changed"], 1)
        self.assertEqual(summary["candidate_only_findings"], 1)
        self.assertEqual(summary["mutable_candidate_images"], 1)
        self.assertFalse(summary["changed_pairing_complete"])

    def test_mutable_to_immutable(self):
        self.write_report(NEW, [vulnerability()])

        summary = self.aggregate(
            [FLOATING], [NEW]
        )["summary"]

        self.assertEqual(summary["unresolved_changed"], 1)
        self.assertEqual(summary["candidate_only_findings"], 1)
        self.assertEqual(summary["mutable_candidate_images"], 0)
        self.assertFalse(summary["changed_pairing_complete"])

    def test_ambiguous_image_pairing(self):
        self.write_report(
            OTHER,
            [vulnerability(severity="CRITICAL")],
        )

        summary = self.aggregate(
            [OLD, NEW], [OTHER]
        )["summary"]

        self.assertEqual(summary["image_statuses"]["ambiguous"], 1)
        self.assertEqual(summary["compared_pairs"], 0)
        self.assertEqual(summary["candidate_only_findings"], 1)
        self.assertFalse(summary["changed_pairing_complete"])

    def test_missing_report(self):
        self.write_report(OLD)

        with self.assertRaisesRegex(
            ValueError, "Missing scan report"
        ):
            self.aggregate([OLD], [NEW])

    def test_incorrect_image_identity(self):
        self.write_report(OLD)

        path = self.write_report(NEW)

        path.write_text(
            json.dumps(report(OTHER)),
            encoding="utf-8",
        )

        with self.assertRaisesRegex(
            ValueError, "Image reference mismatch"
        ):
            self.aggregate([OLD], [NEW])

    def test_invalid_plan_schema(self):
        with self.assertRaisesRegex(
            ValueError, "Unsupported comparison plan schema"
        ):
            ORCHESTRATOR.aggregate(
                {"schema_version": 999},
                self.report_dir,
            )

    def test_inventory_mismatch(self):
        plan = PAIRING.pair_images([OLD], [NEW])

        plan["scan_images"] = [NEW]

        with self.assertRaisesRegex(
            ValueError, "scan inventory do not match"
        ):
            ORCHESTRATOR.aggregate(
                plan,
                self.report_dir,
            )

    def test_duplicate_scan_inventory(self):
        plan = PAIRING.pair_images([OLD], [NEW])

        plan["scan_images"].append(NEW)

        with self.assertRaisesRegex(
            ValueError, "Duplicate scan inventory"
        ):
            ORCHESTRATOR.aggregate(
                plan,
                self.report_dir,
            )

    def test_empty_plan(self):
        summary = self.aggregate([], [])["summary"]

        self.assertEqual(summary["image_entries"], 0)
        self.assertEqual(summary["images_scanned"], 0)
        self.assertEqual(summary["compared_pairs"], 0)
        self.assertTrue(summary["paired_matching_complete"])
        self.assertTrue(summary["changed_pairing_complete"])

    def test_aggregate_severity_accounting(self):
        self.write_report(OLD)

        self.write_report(
            NEW,
            [
                vulnerability(
                    identifier="CVE-2026-0001",
                    severity="HIGH",
                ),
                vulnerability(
                    identifier="CVE-2026-0002",
                    severity="CRITICAL",
                ),
            ],
        )

        self.write_report(
            SECOND,
            [vulnerability(severity="CRITICAL")],
        )

        summary = self.aggregate(
            [OLD], [NEW, SECOND]
        )["summary"]

        self.assertEqual(summary["images_scanned"], 3)
        self.assertEqual(summary["added_findings"], 2)
        self.assertEqual(summary["candidate_only_findings"], 1)

        self.assertEqual(
            summary["added_by_severity"]["HIGH"], 1
        )

        self.assertEqual(
            summary["added_by_severity"]["CRITICAL"], 1
        )

        self.assertEqual(
            summary["candidate_only_by_severity"]["CRITICAL"], 1
        )

    def test_incomplete_vulnerability_matching(self):
        self.write_report(
            OLD,
            [
                vulnerability(
                    version="1.0",
                    path="/old/package",
                ),
            ],
        )

        self.write_report(
            NEW,
            [
                vulnerability(
                    version="1.1",
                    path="/new/package",
                ),
            ],
        )

        summary = self.aggregate(
            [OLD], [NEW]
        )["summary"]

        self.assertEqual(summary["incomplete_pairs"], 1)
        self.assertEqual(summary["ambiguous_groups"], 1)
        self.assertEqual(summary["ambiguous_candidate_findings"], 1)
        self.assertEqual(summary["ambiguous_baseline_findings"], 1)
        self.assertEqual(summary["added_findings"], 0)
        self.assertEqual(summary["removed_findings"], 0)
        self.assertFalse(summary["paired_matching_complete"])

    def test_unrelated_report_is_ignored(self):
        self.write_report(OLD)
        self.write_report(NEW)
        self.write_report(SECOND, [vulnerability()])

        summary = self.aggregate(
            [OLD], [NEW]
        )["summary"]

        self.assertEqual(summary["images_scanned"], 2)
        self.assertEqual(summary["candidate_only_findings"], 0)

    def test_markdown_report(self):
        self.write_report(OLD)
        self.write_report(NEW, [vulnerability()])

        result = self.aggregate([OLD], [NEW])

        markdown = ORCHESTRATOR.markdown_report(result)

        self.assertIn(
            "# Container vulnerability delta",
            markdown,
        )

        self.assertIn(
            "## Comparison limitations",
            markdown,
        )

        self.assertIn(
            "Removed findings are not necessarily confirmed fixes.",
            markdown,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)

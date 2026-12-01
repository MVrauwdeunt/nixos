#!/usr/bin/env python3
"""Regression tests for selective container security audits."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


def load_module(name):
    path = Path(__file__).parent / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PLANNER = load_module("plan-selective-scan")
SCANNER = load_module("scan-sboms")
ASSEMBLER = load_module("assemble-selective-audit")

IMAGE = "docker.io/library/redis:7@sha256:" + "a" * 64
NEW_IMAGE = "docker.io/library/redis:7@sha256:" + "b" * 64
VERSION = "Version: 0.72.0"


class SelectiveAuditTests(unittest.TestCase):

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)

        self.root = Path(self.temporary.name)
        self.baseline = self.root / "baseline"
        self.baseline.mkdir()
        (self.baseline / "sbom").mkdir()

        (self.baseline / "images.txt").write_text(
            IMAGE + "\n"
        )

        self.image_id = PLANNER.REPORTS.image_id(IMAGE)

        self.sbom = (
            self.baseline / "sbom" /
            f"{self.image_id}.cdx.json"
        )

        self.sbom.write_text(json.dumps({
            "bomFormat": "CycloneDX",
            "specVersion": "1.7",
            "metadata": {
                "component": {"name": IMAGE}
            },
            "components": [],
        }))

        self.metadata = {
            "run_id": "100",
            "platform": "linux/amd64",
            "trivy_version": VERSION,
        }

    def plan(self, images=None, **kwargs):
        options = {
            "baseline": self.baseline,
            "trivy_version": VERSION,
        }
        options.update(kwargs)

        with patch.object(
            PLANNER,
            "load_audit",
            return_value=(self.metadata, {}),
        ):
            return PLANNER.plan_scans(
                images if images is not None else [IMAGE],
                **options,
            )

    def test_existing_sbom_reused(self):
        result = self.plan()
        self.assertEqual(
            result["summary"]["sbom_scans"], 1
        )

    def test_new_digest_requires_full_scan(self):
        result = self.plan([IMAGE, NEW_IMAGE])
        self.assertEqual(
            result["summary"]["full_image_scans"], 1
        )
        self.assertEqual(
            result["summary"]["sbom_scans"], 1
        )

    def test_no_baseline_requires_full_scan(self):
        result = self.plan(baseline=None)
        self.assertEqual(
            result["summary"]["full_image_scans"], 1
        )

    def test_forced_full_scan(self):
        result = self.plan(force_full=True)
        self.assertEqual(
            result["summary"]["sbom_scans"], 0
        )

    def test_version_change_requires_full_scan(self):
        result = self.plan(
            trivy_version="Version: 0.0.0"
        )
        self.assertEqual(
            result["summary"]["sbom_scans"], 0
        )

    def test_platform_change_requires_full_scan(self):
        result = self.plan(platform="linux/arm64")
        self.assertEqual(
            result["summary"]["sbom_scans"], 0
        )

    def test_missing_sbom_requires_full_scan(self):
        self.sbom.unlink()
        result = self.plan()
        self.assertEqual(
            result["summary"]["sbom_scans"], 0
        )

    def test_invalid_sbom_requires_full_scan(self):
        self.sbom.write_text("invalid JSON")
        result = self.plan()
        self.assertEqual(
            result["summary"]["sbom_scans"], 0
        )

    def test_mutable_reference_requires_full_scan(self):
        result = self.plan(["redis:latest"])
        self.assertEqual(
            result["summary"]["sbom_scans"], 0
        )

    def test_sbom_scan_failure_falls_back(self):
        plan = self.plan()
        output = self.root / "scan"

        with patch.object(
            SCANNER,
            "scan_sbom",
            side_effect=ValueError("Invalid SBOM"),
        ):
            result = SCANNER.run_plan(
                plan,
                self.baseline,
                output,
                self.root / "cache",
            )

        self.assertEqual(
            result["sbom_scan_failures"], 1
        )
        self.assertEqual(
            result["full_image_scans_required"], 1
        )
        self.assertEqual(
            (output / "image-scans.txt").read_text(),
            IMAGE + "\n",
        )

    def test_complete_inventory_accepted(self):
        result = ASSEMBLER.collect_files(
            {"a.json", "b.json"},
            {"a.json": Path("a.json")},
            {"b.json": Path("b.json")},
        )
        self.assertEqual(len(result), 2)

    def test_duplicate_inventory_rejected(self):
        with self.assertRaises(ValueError):
            ASSEMBLER.collect_files(
                {"a.json"},
                {"a.json": Path("old.json")},
                {"a.json": Path("new.json")},
            )

    def test_incomplete_inventory_rejected(self):
        with self.assertRaises(ValueError):
            ASSEMBLER.collect_files(
                {"a.json", "b.json"},
                {"a.json": Path("a.json")},
                {},
            )

    def test_unexpected_inventory_rejected(self):
        with self.assertRaises(ValueError):
            ASSEMBLER.collect_files(
                {"a.json"},
                {"a.json": Path("a.json")},
                {"b.json": Path("b.json")},
            )


if __name__ == "__main__":
    unittest.main()

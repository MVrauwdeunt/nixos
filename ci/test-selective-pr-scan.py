#!/usr/bin/env python3
"""Regression tests for the selective PR scanning route."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from audit_common import load_module

PR = load_module("run-selective-pr-scan.py")
PAIRING = load_module("pair-container-images.py")

OLD = "docker.io/library/redis:7@sha256:" + "a" * 64
NEW = "docker.io/library/redis:7@sha256:" + "b" * 64
VERSION = "Version: 0.72.0"


class PRScanTests(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name)
        self.cache = self.root / "cache"
        self.workspace = self.root / "work"
        self.reports = self.root / "reports"
        self.inventory = self.root / "images.txt"
        self.baseline = self.root / "baseline"

        (self.baseline / "sbom").mkdir(parents=True)

        (self.baseline / "images.txt").write_text(
            OLD + "\n"
        )

        sbom = (
            self.baseline / "sbom"
            / (PR.REPORTS.image_id(OLD) + ".cdx.json")
        )

        sbom.write_text(json.dumps(dict(
            bomFormat="CycloneDX",
            specVersion="1.7",
            metadata={"component": {"name": OLD}},
            components=[],
        )))

        self.metadata = dict(
            run_id="313",
            platform="linux/amd64",
            trivy_version=VERSION,
        )

        self.full_images = []
        self.sbom_images = []

        for module, name, effect in (
            (
                PR.PLANNER,
                "load_audit",
                lambda _: (self.metadata, {}),
            ),
            (
                PR.SCANNER,
                "prepare_databases",
                self.prepare,
            ),
            (
                PR.SCANNER,
                "scan_sbom",
                self.rescan,
            ),
            (
                PR,
                "full_scan",
                self.full,
            ),
        ):
            patcher = patch.object(
                module, name, side_effect=effect
            )

            setattr(
                self,
                name + "_mock",
                patcher.start(),
            )

            self.addCleanup(patcher.stop)

    def prepare(self, cache):
        for name in (
            "db/trivy.db",
            "java-db/trivy-java.db",
        ):
            path = cache / name
            path.parent.mkdir(
                parents=True, exist_ok=True
            )
            path.write_bytes(b"database")

    def write_report(self, reports, image):
        reports.mkdir(parents=True, exist_ok=True)

        path = (
            reports
            / (PR.REPORTS.image_id(image) + ".json")
        )

        path.write_text(json.dumps({
            "SchemaVersion": 2,
            "ArtifactType": "container_image",
            "ArtifactName": image,
            "Results": [{
                "Class": "os-pkgs",
                "Type": "alpine",
            }],
        }))

    def rescan(
        self, entry, baseline, reports, sboms, cache
    ):
        self.sbom_images.append(entry["image"])
        self.write_report(reports, entry["image"])

    def full(self, inventory, reports, cache):
        for image in inventory.read_text().splitlines():
            self.full_images.append(image)
            self.write_report(reports, image)

    def run_scan(
        self,
        before=(OLD,),
        after=(NEW,),
        baseline=True,
        version=VERSION,
    ):
        plan = PAIRING.pair_images(before, after)

        self.inventory.write_text("".join(
            image + "\n"
            for image in plan["scan_images"]
        ))

        result = PR.run(
            plan,
            self.inventory,
            self.workspace,
            self.reports,
            self.cache,
            self.baseline if baseline else None,
            version,
        )

        PR.REPORTS.aggregate(plan, self.reports)

        return result

    def test_unchanged_images_skip_all_network_and_scans(
        self,
    ):
        result = self.run_scan(after=(OLD,))

        self.assertEqual(
            result["images_selected"], 0
        )

        self.prepare_databases_mock.assert_not_called()
        self.load_audit_mock.assert_not_called()
        self.full_scan_mock.assert_not_called()
        self.scan_sbom_mock.assert_not_called()

    def test_mixed_scan_methods(self):
        result = self.run_scan()

        self.assertEqual(
            result["methods"],
            {OLD: "sbom", NEW: "image"},
        )

        self.assertEqual(
            result["baseline_run_id"], "313"
        )

        self.assertEqual(self.sbom_images, [OLD])
        self.assertEqual(self.full_images, [NEW])

        self.prepare_databases_mock.assert_called_once()

        self.assertEqual(
            len(result["database_sha256"]), 2
        )

    def test_missing_baseline_scans_both_images(self):
        result = self.run_scan(baseline=False)

        self.assertEqual(
            result["full_image_scans_required"], 2
        )

        self.assertCountEqual(
            self.full_images, [OLD, NEW]
        )

    def test_version_change_scans_both_images(self):
        result = self.run_scan(
            version="Version: 0.0.0"
        )

        self.assertEqual(
            result["full_image_scans_required"], 2
        )

        self.scan_sbom_mock.assert_not_called()

    def test_invalid_sbom_falls_back(self):
        self.scan_sbom_mock.side_effect = ValueError(
            "Invalid SBOM"
        )

        result = self.run_scan()

        self.assertEqual(
            result["sbom_scan_failures"], 1
        )

        self.assertCountEqual(
            self.full_images, [OLD, NEW]
        )

    def test_database_mutation_fails(self):
        def changed(inventory, reports, cache):
            self.full(inventory, reports, cache)

            (cache / "db/trivy.db").write_bytes(
                b"changed"
            )

        self.full_scan_mock.side_effect = changed

        with self.assertRaisesRegex(
            ValueError, "database changed"
        ):
            self.run_scan()

        self.assertFalse(self.reports.exists())

    def test_missing_report_fails(self):
        self.full_scan_mock.side_effect = (
            lambda *args: None
        )

        with self.assertRaisesRegex(
            ValueError, "Inventory mismatch"
        ):
            self.run_scan()

    def test_inventory_mismatch_fails_before_network(
        self,
    ):
        self.inventory.write_text(OLD + "\n")

        with self.assertRaisesRegex(
            ValueError, "scan list differ"
        ):
            PR.run(
                PAIRING.pair_images([OLD], [NEW]),
                self.inventory,
                self.workspace,
                self.reports,
                self.cache,
            )

        self.prepare_databases_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Regression tests for historical audit comparisons."""

import json
import tempfile
import unittest
from pathlib import Path

from audit_common import (
    REPORTS,
    identity,
    load_audit,
    load_module,
    repository,
)

comparison = load_module("compare-audits.py")

A = "sha256:" + "a" * 64
B = "sha256:" + "b" * 64

NAME = "docker.io/library/test"


def audit(root, day, entries):
    root.mkdir()
    (root / "reports").mkdir()

    meta = {
        "branch": "main",
        "platform": "linux/amd64",
        "scan_exit_code": 0,
        "sbom_exit_code": 0,
        "images_selected": len(entries),
        "reports_generated": len(entries),
        "sboms_generated": len(entries),
        "run_id": str(day),
        "started_at": f"2026-11-{day:02d}T03:00:00Z",
    }

    (root / "metadata.json").write_text(
        json.dumps(meta)
    )

    (root / "images.txt").write_text(
        "\n".join(ref for ref, _, _ in entries)
    )

    for ref, digest, ids in entries:
        report = {
            "SchemaVersion": 2,
            "ArtifactName": ref,
            "ArtifactType": "container_image",
            "Metadata": {
                "RepoDigests": ["test@" + digest],
            },
            "Results": [
                {
                    "Class": "os-pkgs",
                    "Type": "debian",
                    "Vulnerabilities": [
                        {
                            "VulnerabilityID": i,
                            "PkgName": "pkg",
                            "Severity": "HIGH",
                            "InstalledVersion": "1",
                        }
                        for i in ids
                    ],
                }
            ],
        }

        filename = REPORTS.image_id(ref) + ".json"

        (root / "reports" / filename).write_text(
            json.dumps(report)
        )

    return root


class HistoricalTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def compare(self, before, after):
        return comparison.compare_audits(
            audit(self.root / "before", 1, before),
            audit(self.root / "after", 2, after),
        )

    def test_repository(self):
        self.assertEqual(
            repository("test:latest"),
            NAME,
        )

        self.assertEqual(
            repository("docker.io/test:latest"),
            NAME,
        )

    def test_same_digest_new_finding(self):
        result = self.compare(
            [
                (NAME + ":latest", A, []),
            ],
            [
                (NAME + ":1@" + A, A, ["CVE-1"]),
            ],
        )

        self.assertEqual(
            result["summary"]["same_digest"], 1
        )

        self.assertEqual(
            result["summary"]["added"], 1
        )

    def test_alias_deduplication(self):
        result = self.compare(
            [
                (NAME + ":latest", A, []),
                (NAME + ":1@" + A, A, []),
            ],
            [
                (NAME + ":1@" + A, A, []),
            ],
        )

        self.assertEqual(
            result["baseline_aliases"], 1
        )

        self.assertEqual(
            result["summary"]["compared_pairs"], 1
        )

        self.assertEqual(
            result["summary"]["removed_image"], 0
        )

    def test_conflicting_aliases(self):
        with self.assertRaisesRegex(
            ValueError,
            "Conflicting alias",
        ):
            self.compare(
                [
                    (NAME + ":latest", A, []),
                    (NAME + ":1@" + A, A, ["CVE-1"]),
                ],
                [
                    (NAME + ":1@" + A, A, []),
                ],
            )

    def test_update(self):
        result = self.compare(
            [
                (NAME + ":1@" + A, A, ["CVE-1"]),
            ],
            [
                (NAME + ":2@" + B, B, []),
            ],
        )

        self.assertEqual(
            result["summary"]["possible_update"], 1
        )

        self.assertEqual(
            result["summary"]["removed"], 1
        )

    def test_missing_digest(self):
        with self.assertRaisesRegex(
            ValueError,
            "No unambiguous digest",
        ):
            identity(
                NAME + ":latest",
                {"Metadata": {}},
            )

    def test_missing_report(self):
        path = audit(
            self.root / "before",
            1,
            [(NAME + ":latest", A, [])],
        )

        next(
            (path / "reports").glob("*.json")
        ).unlink()

        with self.assertRaisesRegex(
            ValueError,
            "inventory mismatch",
        ):
            load_audit(path)

    def test_failed_scan(self):
        path = audit(
            self.root / "before",
            1,
            [(NAME + ":latest", A, [])],
        )

        meta = json.loads(
            (path / "metadata.json").read_text()
        )

        meta["scan_exit_code"] = 1

        (path / "metadata.json").write_text(
            json.dumps(meta)
        )

        with self.assertRaisesRegex(
            ValueError,
            "Incomplete audit",
        ):
            load_audit(path)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Regression tests for historical Forgejo audit retrieval."""

import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from audit_common import load_module

fetch = load_module("fetch-previous-audit.py")


def run(run_id=222, **changes):
    result = {
        "id": run_id,
        "workflow_id": "security-audit.yml",
        "status": "success",
        "prettyref": "main",
        "trigger_event": "schedule",
        "is_fork_pull_request": False,
        "commit_sha": "a" * 40,
    }

    result.update(changes)

    return result


def artifact(attempt=1, **changes):
    result = {
        "id": attempt,
        "run_id": 222,
        "name": f"security-audit-222-{attempt}",
        "expired": False,
        "size_in_bytes": 100,
    }

    result.update(changes)

    return result


class SelectionTests(unittest.TestCase):

    def test_successful_previous_run(self):
        self.assertTrue(
            fetch.eligible_run(run(), 260)
        )

    def test_current_run_rejected(self):
        self.assertFalse(
            fetch.eligible_run(run(260), 260)
        )

    def test_future_run_rejected(self):
        self.assertFalse(
            fetch.eligible_run(run(261), 260)
        )

    def test_failed_run_rejected(self):
        self.assertFalse(
            fetch.eligible_run(
                run(status="failure"), 260
            )
        )

    def test_other_branch_rejected(self):
        self.assertFalse(
            fetch.eligible_run(
                run(prettyref="development"), 260
            )
        )

    def test_other_workflow_rejected(self):
        self.assertFalse(
            fetch.eligible_run(
                run(workflow_id="nix-check.yml"), 260
            )
        )

    def test_fork_rejected(self):
        self.assertFalse(
            fetch.eligible_run(
                run(is_fork_pull_request=True), 260
            )
        )

    def test_pull_request_rejected(self):
        self.assertFalse(
            fetch.eligible_run(
                run(trigger_event="pull_request"), 260
            )
        )

    def test_expired_artifact_ignored(self):
        self.assertIsNone(
            fetch.select_artifact(
                run(),
                [artifact(expired=True)],
            )
        )

    def test_latest_attempt_selected(self):
        selected = fetch.select_artifact(
            run(),
            [artifact(1), artifact(3), artifact(2)],
        )

        self.assertEqual(selected["id"], 3)

    def test_delta_artifact_ignored(self):
        self.assertIsNone(
            fetch.select_artifact(
                run(),
                [
                    artifact(
                        name="security-delta-222-1"
                    )
                ],
            )
        )

    def test_artifact_run_mismatch(self):
        with self.assertRaisesRegex(
            ValueError, "run ID mismatch"
        ):
            fetch.select_artifact(
                run(),
                [artifact(run_id=999)],
            )

    def test_duplicate_attempt_rejected(self):
        with self.assertRaisesRegex(
            ValueError, "Ambiguous audit artifact"
        ):
            fetch.select_artifact(
                run(),
                [artifact(), artifact(id=99)],
            )

    def test_latest_eligible_run_selected(self):
        with patch.object(
            fetch,
            "pages",
            side_effect=[
                [
                    run(260),
                    run(240, status="failure"),
                    run(222),
                    run(200),
                ],
                [artifact()],
            ],
        ):
            selected_run, selected_artifact = (
                fetch.find_previous_audit(
                    "https://forgejo.example/api/v1/repos/test/repo",
                    {},
                    260,
                )
            )

        self.assertEqual(selected_run["id"], 222)
        self.assertEqual(selected_artifact["id"], 1)

    def test_no_previous_run(self):
        with patch.object(
            fetch, "pages", return_value=[]
        ):
            self.assertIsNone(
                fetch.find_previous_audit(
                    "https://forgejo.example/api/v1/repos/test/repo",
                    {},
                    260,
                )
            )


class ArchiveTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

        self.destination = (
            Path(self.tmp.name) / "baseline"
        )

    def extract(self, filename):
        buffer = io.BytesIO()

        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr(filename, "test")

        fetch.extract_audit(
            buffer.getvalue(),
            self.destination,
            run(),
            artifact(),
            {},
        )

    def test_path_traversal_rejected(self):
        with self.assertRaisesRegex(
            ValueError, "Unsafe ZIP path"
        ):
            self.extract("../outside")

        self.assertFalse(self.destination.exists())

    def test_absolute_path_rejected(self):
        with self.assertRaisesRegex(
            ValueError, "Unsafe ZIP path"
        ):
            self.extract("/outside")

        self.assertFalse(self.destination.exists())

    def test_missing_metadata_rejected(self):
        with self.assertRaisesRegex(
            ValueError, "Missing artifact member"
        ):
            self.extract("images.txt")

        self.assertFalse(self.destination.exists())


if __name__ == "__main__":
    unittest.main()

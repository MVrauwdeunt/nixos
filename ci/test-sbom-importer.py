
#!/usr/bin/env python3
"""Tests for SBOM importer identity validation and artifact isolation."""

import importlib.util
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "modules/services/sbom-importer.py"
)

spec = importlib.util.spec_from_file_location(
    "sbom_importer",
    MODULE_PATH,
)

importer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(importer)


REPOSITORY = "docker.io/boulderbadgedad/soulsync"
DIGEST = "sha256:" + "a" * 64
OTHER_DIGEST = "sha256:" + "b" * 64


class ImageIdentityTests(unittest.TestCase):
    """Validate immutable container image identities."""

    def test_pinned_image(self):
        image = f"{REPOSITORY}:3.7.0@{DIGEST}"

        self.assertEqual(
            importer.project_identity(image, {}),
            (REPOSITORY, DIGEST),
        )

    def test_mutable_image_with_valid_digest(self):
        report = {
            "Metadata": {
                "RepoDigests": [
                    f"{REPOSITORY}@{DIGEST}",
                ],
            },
        }

        self.assertEqual(
            importer.project_identity(
                f"{REPOSITORY}:latest",
                report,
            ),
            (REPOSITORY, DIGEST),
        )

    def test_missing_digest(self):
        with self.assertRaises(
            importer.ArtifactIdentityError
        ):
            importer.project_identity(
                f"{REPOSITORY}:latest",
                {},
            )

    def test_ambiguous_digest(self):
        report = {
            "Metadata": {
                "RepoDigests": [
                    f"{REPOSITORY}@{DIGEST}",
                    f"{REPOSITORY}@{OTHER_DIGEST}",
                ],
            },
        }

        with self.assertRaises(
            importer.ArtifactIdentityError
        ):
            importer.project_identity(
                f"{REPOSITORY}:latest",
                report,
            )

    def test_unrelated_repository_digest(self):
        report = {
            "Metadata": {
                "RepoDigests": [
                    f"docker.io/example/other@{DIGEST}",
                ],
            },
        }

        with self.assertRaises(
            importer.ArtifactIdentityError
        ):
            importer.project_identity(
                f"{REPOSITORY}:latest",
                report,
            )

    def test_duplicate_identical_digests(self):
        report = {
            "Metadata": {
                "RepoDigests": [
                    f"{REPOSITORY}@{DIGEST}",
                    f"{REPOSITORY}@{DIGEST}",
                ],
            },
        }

        self.assertEqual(
            importer.project_identity(
                f"{REPOSITORY}:latest",
                report,
            ),
            (REPOSITORY, DIGEST),
        )

    def test_invalid_pinned_digest(self):
        with self.assertRaises(ValueError) as error:
            importer.project_identity(
                f"{REPOSITORY}:3.7.0@sha256:invalid",
                {},
            )

        self.assertNotIsInstance(
            error.exception,
            importer.ArtifactIdentityError,
        )

    def test_pinned_digest_takes_precedence(self):
        report = {
            "Metadata": {
                "RepoDigests": [
                    f"{REPOSITORY}@{OTHER_DIGEST}",
                ],
            },
        }

        self.assertEqual(
            importer.project_identity(
                f"{REPOSITORY}:3.7.0@{DIGEST}",
                report,
            ),
            (REPOSITORY, DIGEST),
        )


class ArtifactIsolationTests(unittest.TestCase):
    """Validate importer control flow and persistent state."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.state = Path(self.temp.name)
        self.database = self.state / "state.sqlite3"

        self.runs = [
            self.make_run(100),
            self.make_run(101),
        ]

        # Isolate tests from production credentials and state.
        self.start_patch(
            patch.dict(
                importer.os.environ,
                {"STATE_DIRECTORY": str(self.state)},
            )
        )

        self.start_patch(
            patch.object(
                importer.sys,
                "argv",
                ["sbom-importer.py"],
            )
        )

        self.start_patch(
            patch.object(
                importer,
                "credential",
                return_value="test",
            )
        )

        # Simulate the external Forgejo API.
        self.start_patch(
            patch.object(
                importer,
                "pages",
                side_effect=self.pages,
            )
        )

        self.request_mock = self.start_patch(
            patch.object(
                importer,
                "request",
                side_effect=self.request,
            )
        )

        self.validate_mock = self.start_patch(
            patch.object(
                importer,
                "validate_archive",
                side_effect=self.validate_archive,
            )
        )

        # Simulate Dependency-Track uploads and processing.
        self.upload_mock = self.start_patch(
            patch.object(
                importer,
                "upload",
                return_value=(
                    "test-project",
                    "test-token",
                ),
            )
        )

        self.start_patch(
            patch.object(importer, "poll")
        )

    def start_patch(self, patcher):
        """Start a mock and register automatic cleanup."""

        mock = patcher.start()
        self.addCleanup(patcher.stop)

        return mock

    @staticmethod
    def make_run(run_id):
        """Generate a trusted successful audit run."""

        return {
            "id": run_id,
            "workflow_id": "security-audit.yml",
            "status": "success",
            "prettyref": "main",
            "trigger_event": "schedule",
            "is_fork_pull_request": False,
        }

    def pages(self, url, headers, *args):
        """Simulate paginated Forgejo API responses."""

        if url.endswith("/actions/runs"):
            return iter(self.runs)

        for run in self.runs:
            run_id = run["id"]

            if url.endswith(f"/runs/{run_id}/artifacts"):
                return iter([
                    {
                        "id": run_id,
                        "run_id": run_id,
                        "name": (
                            f"security-audit-{run_id}-1"
                        ),
                        "expired": False,
                        "size_in_bytes": 100,
                    }
                ])

        raise AssertionError(
            f"Unexpected URL: {url}"
        )

    @staticmethod
    def request(url, headers, **kwargs):
        """Simulate a successful artifact download."""

        return b"mock archive"

    @staticmethod
    def validate_archive(raw, run, artifact):
        """Simulate historical and valid audit artifacts."""

        if artifact["id"] == 100:
            raise importer.ArtifactIdentityError(
                "No unambiguous repository digest"
            )

        return [
            (
                "test-image-hash",
                REPOSITORY,
                DIGEST,
                b'{"bomFormat": "CycloneDX"}',
            )
        ]

    def query(self, statement):
        """Inspect the actual persistent SQLite database."""

        with closing(
            sqlite3.connect(self.database)
        ) as db:
            return db.execute(statement).fetchall()

    def test_rejected_artifact_does_not_block_next(self):
        """A rejected historical artifact must not block imports."""

        importer.main()

        rejected = self.query(
            "SELECT id, reason FROM rejected_artifacts"
        )

        self.assertEqual(len(rejected), 1)
        self.assertEqual(rejected[0][0], 100)

        self.assertIn(
            "No unambiguous repository digest",
            rejected[0][1],
        )

        self.assertEqual(
            self.query("SELECT id FROM artifacts"),
            [(101,)],
        )

        self.assertEqual(
            self.query(
                """
                SELECT artifact_id, image_hash, status
                FROM uploads
                """
            ),
            [
                (
                    101,
                    "test-image-hash",
                    "accepted",
                )
            ],
        )

        self.upload_mock.assert_called_once()

    def test_invalid_bom_does_not_block_remaining_uploads(self):
        def validate(raw, run, artifact):
            if artifact["id"] == 100:
                return [
                    ("bad", REPOSITORY, DIGEST, b"bad"),
                    ("good", REPOSITORY, OTHER_DIGEST, b"good"),
                ]

            return [
                ("bad", REPOSITORY, DIGEST, b"corrected")
            ]

        self.validate_mock.side_effect = validate

        self.upload_mock.side_effect = [
            importer.BOMSchemaError("Invalid schema"),
            ("project", "token"),
            ("project", "token"),
        ]

        importer.main()

        self.assertEqual(
            self.query(
                "SELECT artifact_id, image_hash FROM rejected_boms"
            ),
            [(100, "bad")],
        )

        self.assertEqual(
            self.query(
                """
                SELECT artifact_id, image_hash
                FROM uploads ORDER BY artifact_id
                """
            ),
            [(100, "good"), (101, "bad")],
        )

        self.assertEqual(
            self.query("SELECT id FROM artifacts ORDER BY id"),
            [(100,), (101,)],
        )

        self.upload_mock.reset_mock()

        importer.main()

        self.upload_mock.assert_not_called()

    def test_unrelated_http_error_remains_retryable(self):
        for status in (400, 401, 403, 429, 503):
            with self.subTest(status=status):
                self.upload_mock.side_effect = (
                    importer.urllib.error.HTTPError(
                        "http://example.invalid",
                        status,
                        "Error",
                        {},
                        None,
                    )
                )

                with self.assertRaises(
                    importer.urllib.error.HTTPError
                ):
                    importer.main()

                self.assertEqual(
                    self.query("SELECT * FROM rejected_boms"),
                    [],
                )

                self.assertEqual(
                    self.query("SELECT * FROM artifacts"),
                    [],
                )

        self.upload_mock.side_effect = None

        importer.main()

        self.assertEqual(
            self.query("SELECT id FROM artifacts"),
            [(101,)],
        )

    def test_schema_error_detection_is_strict(self):
        body = (
            '{"status":400,'
            '"title":"The uploaded BOM is invalid",'
            '"detail":"Schema validation failed"}'
        )

        self.assertTrue(
            importer.is_bom_schema_error(400, body)
        )

        self.assertFalse(
            importer.is_bom_schema_error(503, body)
        )

        self.assertFalse(
            importer.is_bom_schema_error(400, '{}')
        )

        self.assertFalse(
            importer.is_bom_schema_error(400, 'not JSON')
        )

    def test_second_run_skips_processed_artifacts(self):
        """Repeated execution must not repeat accepted uploads."""

        importer.main()

        self.request_mock.reset_mock()
        self.validate_mock.reset_mock()
        self.upload_mock.reset_mock()

        importer.main()

        self.request_mock.assert_not_called()
        self.validate_mock.assert_not_called()
        self.upload_mock.assert_not_called()

        self.assertEqual(
            self.query("SELECT id FROM rejected_artifacts"),
            [(100,)],
        )

        self.assertEqual(
            self.query("SELECT id FROM artifacts"),
            [(101,)],
        )

        self.assertEqual(
            self.query("SELECT COUNT(*) FROM uploads"),
            [(1,)],
        )

    def test_temporary_download_failure_is_not_rejected(self):
        """Temporary network failures must remain retryable."""

        self.request_mock.side_effect = TimeoutError(
            "Temporary network failure"
        )

        with self.assertRaises(TimeoutError):
            importer.main()

        self.assertEqual(
            self.query("SELECT id FROM rejected_artifacts"),
            [],
        )

        self.assertEqual(
            self.query("SELECT id FROM artifacts"),
            [],
        )

        self.upload_mock.assert_not_called()

        # Restore connectivity and retry.
        self.request_mock.side_effect = self.request

        importer.main()

        self.upload_mock.assert_called_once()

        self.assertEqual(
            self.query("SELECT id FROM rejected_artifacts"),
            [(100,)],
        )

        self.assertEqual(
            self.query("SELECT id FROM artifacts"),
            [(101,)],
        )

    def test_other_validation_failure_is_not_ignored(self):
        """Unexpected security validation failures must propagate."""

        self.validate_mock.side_effect = ValueError(
            "Unsafe ZIP path"
        )

        with self.assertRaisesRegex(
            ValueError,
            "Unsafe ZIP",
        ):
            importer.main()

        self.assertEqual(
            self.query("SELECT id FROM rejected_artifacts"),
            [],
        )

        self.assertEqual(
            self.query("SELECT id FROM artifacts"),
            [],
        )

        self.upload_mock.assert_not_called()

    def test_dry_run_does_not_modify_persistent_state(self):
        """Dry runs must not create persistent state or upload BOMs."""

        with patch.object(
            importer.sys,
            "argv",
            ["sbom-importer.py", "--dry-run"],
        ):
            importer.main()

        self.assertFalse(self.database.exists())
        self.upload_mock.assert_not_called()

        self.assertEqual(
            self.validate_mock.call_count,
            2,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)

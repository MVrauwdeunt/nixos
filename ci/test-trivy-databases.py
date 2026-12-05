#!/usr/bin/env python3
"""Exercise trusted database snapshots and fail-closed preparation."""

from datetime import datetime, timedelta, timezone
import fcntl
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import trivy_databases as D

VERSION = "Version: 0.72.0"


def write_database(root, name, age=1, lifetime=None):
    schema, filename = (
        (2, "trivy.db") if name == "db"
        else (1, "trivy-java.db")
    )
    lifetime = lifetime or (24 if schema == 2 else 72)
    now = datetime.now(timezone.utc)
    updated = now - timedelta(hours=age)
    directory = root / name
    directory.mkdir(parents=True, exist_ok=True)

    (directory / filename).write_bytes(b"mock database")

    (directory / "metadata.json").write_text(json.dumps({
        "Version": schema,
        "UpdatedAt": updated.isoformat(),
        "NextUpdate": (
            updated + timedelta(hours=lifetime)
        ).isoformat(),
        "DownloadedAt": now.isoformat(),
    }))


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)

        root = Path(tmp.name)
        self.source = root / "source"
        self.source.mkdir()
        (self.source / "snapshot.lock").touch()

        self.snapshot = self.source / "snapshot.test"
        self.snapshot.mkdir()
        (self.source / "current").symlink_to(self.snapshot.name)

        self.cache = root / "cache"
        self.cache.mkdir()

        for name in ("db", "java-db"):
            write_database(self.snapshot, name)

        (self.snapshot / "trivy-version").write_text(VERSION + "\n")
        self.write_manifest()

    def write_manifest(self):
        (self.snapshot / "SHA256SUMS").write_text(
            D.manifest(self.snapshot)
        )

    def seed(self):
        return D.seed(self.cache, self.source, VERSION)

    def assert_rejected(self):
        self.assertFalse(self.seed())
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_valid_snapshot(self):
        self.assertTrue(self.seed())
        D.validate_metadata(self.cache)

        for name in D.FILES[:-1]:
            self.assertEqual(
                (self.cache / name).read_bytes(),
                (self.snapshot / name).read_bytes(),
            )

    def test_corrupt_database(self):
        (self.snapshot / "db/trivy.db").write_bytes(b"modified")
        self.assert_rejected()

    def test_expired_java_database(self):
        write_database(self.snapshot, "java-db", age=73)
        self.write_manifest()
        self.assert_rejected()

    def test_old_vulnerability_database(self):
        write_database(self.snapshot, "db", age=25, lifetime=48)
        self.write_manifest()
        self.assert_rejected()

    def test_future_database(self):
        write_database(self.snapshot, "db", age=-1)
        self.write_manifest()
        self.assert_rejected()

    def test_version_mismatch(self):
        (self.snapshot / "trivy-version").write_text(
            "Version: 0.0.0\n"
        )
        self.write_manifest()
        self.assert_rejected()

    def test_missing_snapshot(self):
        (self.source / "current").unlink()
        self.assert_rejected()

    def test_locked_snapshot(self):
        with (self.source / "snapshot.lock").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assert_rejected()

    def test_symlink_database(self):
        path = self.snapshot / "db/trivy.db"
        target = self.snapshot / "other.db"
        path.rename(target)
        path.symlink_to(target)
        self.assert_rejected()

    def test_existing_job_cache_not_overwritten(self):
        write_database(self.cache, "db")
        self.assertFalse(self.seed())
        self.assertFalse((self.cache / "java-db").exists())

    def prepare(self):
        with patch.object(
            D.subprocess, "check_output", return_value=VERSION
        ):
            D.prepare_databases(self.cache, self.source)

    def test_valid_snapshot_skips_network(self):
        with patch.object(D, "command") as command:
            self.prepare()
            command.assert_not_called()

    def test_missing_snapshot_uses_normal_preparation(self):
        (self.source / "current").unlink()

        def download(args):
            name = (
                "java-db" if args[-1] == "--download-java-db-only"
                else "db"
            )
            write_database(self.cache, name)

        with patch.object(D, "command", side_effect=download) as command:
            self.prepare()
            self.assertEqual(command.call_count, 2)

    def test_expired_local_java_forces_refresh(self):
        write_database(self.cache, "db")
        write_database(self.cache, "java-db", age=73)

        commands = []

        def download(args):
            commands.append(args[-1])
            if args[-1] == "--download-java-db-only":
                write_database(self.cache, "java-db")

        with patch.object(D, "command", side_effect=download):
            self.prepare()

        self.assertEqual(commands, [
            "--download-db-only",
            "--java-db",
            "--download-java-db-only",
        ])

    def test_download_failure_propagates(self):
        (self.source / "current").unlink()

        with patch.object(
            D, "command",
            side_effect=subprocess.CalledProcessError(1, "trivy")
        ):
            with self.assertRaises(subprocess.CalledProcessError):
                self.prepare()

    def test_stale_registry_data_rejected(self):
        (self.source / "current").unlink()

        def download(args):
            name = (
                "java-db" if args[-1] == "--download-java-db-only"
                else "db"
            )
            write_database(self.cache, name, age=80)

        with patch.object(D, "command", side_effect=download):
            with self.assertRaises(ValueError):
                self.prepare()


if __name__ == "__main__":
    unittest.main()

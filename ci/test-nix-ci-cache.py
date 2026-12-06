#!/usr/bin/env python3
"""Test content-aware Nix CI cache refresh."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "hosts/brokkr/nix-ci-cache.nix"


class CacheRefreshTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.script = subprocess.check_output(
            [
                "nix", "eval", "--raw",
                "--file", str(MODULE),
                "--apply",
                "f: (f { config = {}; pkgs = {}; })"
                ".systemd.services.nix-ci-cache.script",
            ],
            text=True,
        )

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name)

        self.cache = self.root / "cache"
        self.state = self.root / "state"
        self.runtime = self.root / "runtime"
        self.repo = self.root / "repo"
        self.bin = self.root / "bin"

        for directory in (
            self.cache, self.state, self.runtime,
            self.repo, self.bin,
        ):
            directory.mkdir()

        self.manifest = self.state / "manifest"
        self.nar = self.cache / "nar" / "test.nar.xz"
        self.log = self.root / "commands"

        self.env = os.environ.copy()
        self.env.update({
            "STATE_DIRECTORY": str(self.state),
            "RUNTIME_DIRECTORY": str(self.runtime),
            "TEST_CACHE": str(self.cache),
            "TEST_LOG": str(self.log),
            "TEST_VERIFY_FAIL": "0",
            "PATH": f"{self.bin}:{os.environ['PATH']}",
        })

        self.git("init", "-q", "-b", "main")

        (self.repo / "flake.nix").write_text("{}\n")
        self.update_flake("initial")

        # Mock only Nix archive and verification.
        mock = self.bin / "nix"

        mock.write_text(
            f"#!{sys.executable}\n" + '''
import json
import os
from pathlib import Path
import sys

cache = Path(os.environ["TEST_CACHE"])
args = sys.argv[1:]

with open(os.environ["TEST_LOG"], "a") as log:
    log.write(" ".join(args[:2]) + "\\n")

if args[:2] == ["flake", "archive"]:
    (cache / "nar").mkdir(exist_ok=True)
    (cache / "nar/test.nar.xz").write_bytes(b"test archive")
    (cache / "test.narinfo").write_text(
        "URL: nar/test.nar.xz\\n"
    )
    print(json.dumps({
        "path": "/nix/store/test-source",
        "inputs": {},
    }))
elif args[:2] == ["store", "verify"]:
    assert "--stdin" in args
    assert sys.stdin.read().strip() == "/nix/store/test-source"
    sys.exit(int(os.environ["TEST_VERIFY_FAIL"]))
else:
    sys.exit(99)
'''
        )

        mock.chmod(0o755)

        self.test_script = self.root / "refresh.sh"

        script = self.script.replace(
            "/var/lib/nix-ci-cache",
            str(self.cache),
        ).replace(
            "https://forgejo.fiordland-gar.ts.net/zanbee/nixos.git",
            f"file://{self.repo}",
        )

        self.assertIn(str(self.cache), script)
        self.assertIn(f"file://{self.repo}", script)

        self.test_script.write_text(script)

    def git(self, *args):
        subprocess.run(
            [
                "git", "-C", str(self.repo),
                "-c", "user.name=CI Test",
                "-c", "user.email=ci@example.invalid",
                "-c", "commit.gpgsign=false",
                *args,
            ],
            check=True,
            capture_output=True,
        )

    def update_flake(self, content):
        (self.repo / "flake.lock").write_text(content)
        self.git("add", "flake.nix", "flake.lock")
        self.git("commit", "-qm", "Update flake")

    def refresh(self, success=True):
        result = subprocess.run(
            ["bash", str(self.test_script)],
            env=self.env,
            capture_output=True,
            text=True,
        )

        output = result.stdout + result.stderr

        if success:
            self.assertEqual(result.returncode, 0, output)
        else:
            self.assertNotEqual(result.returncode, 0, output)

        return output

    def archive_count(self):
        return self.log.read_text().splitlines().count(
            "flake archive"
        )

    def test_initial_refresh(self):
        self.refresh()
        self.assertTrue(self.manifest.is_file())
        self.assertEqual(self.archive_count(), 1)

    def test_unchanged_flake_skips_archive(self):
        self.refresh()
        output = self.refresh()
        self.assertIn("skipping archive", output)
        self.assertEqual(self.archive_count(), 1)

    def test_changed_flake_refreshes_cache(self):
        self.refresh()
        previous = self.manifest.read_bytes()
        self.update_flake("updated")
        self.refresh()
        self.assertEqual(self.archive_count(), 2)
        self.assertNotEqual(
            previous, self.manifest.read_bytes()
        )

    def test_missing_nar_detected(self):
        self.refresh()
        self.nar.unlink()
        output = self.refresh(success=False)
        self.assertIn("Cache integrity check failed", output)
        self.assertEqual(self.archive_count(), 1)

    def test_corrupted_nar_detected(self):
        self.refresh()
        self.nar.write_bytes(b"corrupted")
        output = self.refresh(success=False)
        self.assertIn("Cache integrity check failed", output)
        self.assertEqual(self.archive_count(), 1)

    def test_failed_verification_preserves_manifest(self):
        self.refresh()
        previous = self.manifest.read_bytes()
        self.update_flake("updated")
        self.env["TEST_VERIFY_FAIL"] = "1"
        self.refresh(success=False)
        self.assertEqual(
            previous, self.manifest.read_bytes()
        )


if __name__ == "__main__":
    unittest.main()

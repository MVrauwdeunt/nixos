#!/usr/bin/env python3
"""Verify conservative Brokkr CI image retention."""

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]

spec = importlib.util.spec_from_file_location(
    "image_maintenance",
    ROOT / "hosts/brokkr/image-maintenance.py",
)

M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

HISTORY = [
    f"{M.REPOSITORY}@sha256:{n:064x}"
    for n in range(1, 6)
]


def image(n):
    reference = HISTORY[n - 1]

    return {
        "Id": f"{n:064x}",
        "Digest": reference.split("@")[1],
        "RepoTags": [],
        "RepoDigests": [reference],
    }


class ImageRetentionTests(unittest.TestCase):

    def setUp(self):
        self.images = [image(n) for n in range(1, 6)]

    def test_only_obsolete_images_selected(self):
        self.assertEqual(
            M.plan(HISTORY, self.images),
            [
                (f"{4:064x}", HISTORY[3]),
                (f"{5:064x}", HISTORY[4]),
            ],
        )

    def test_active_image_missing(self):
        with self.assertRaises(ValueError):
            M.plan(HISTORY, self.images[1:])

    def test_duplicate_history_rejected(self):
        with self.assertRaises(ValueError):
            M.plan(HISTORY + [HISTORY[0]], self.images)

    def test_invalid_reference_rejected(self):
        with self.assertRaises(ValueError):
            M.plan(
                HISTORY + ["docker.io/library/alpine:latest"],
                self.images,
            )

    def test_insufficient_history_rejected(self):
        with self.assertRaises(ValueError):
            M.plan(HISTORY[:2], self.images)

    def test_unknown_image_preserved(self):
        unknown = image(5)
        unknown["RepoDigests"] = [
            f"{M.REPOSITORY}@sha256:" + "f" * 64
        ]

        self.assertEqual(
            M.plan(HISTORY, self.images[:3] + [unknown]),
            [],
        )

    def test_tagged_image_preserved(self):
        self.images[3]["RepoTags"] = [
            f"{M.REPOSITORY}:rollback"
        ]

        self.assertEqual(
            M.plan(HISTORY, self.images),
            [(f"{5:064x}", HISTORY[4])],
        )

    def test_aliased_image_preserved(self):
        self.images[3]["RepoDigests"].append(
            HISTORY[0]
        )

        self.assertEqual(
            M.plan(HISTORY, self.images),
            [(f"{5:064x}", HISTORY[4])],
        )

    def test_digest_mismatch_preserved(self):
        self.images[3]["Digest"] = "sha256:" + "f" * 64

        self.assertEqual(
            M.plan(HISTORY, self.images),
            [(f"{5:064x}", HISTORY[4])],
        )


class CleanupExecutionTests(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.history = Path(temporary.name) / "history.json"
        self.history.write_text(json.dumps(HISTORY))

        self.images = [image(n) for n in range(1, 6)]
        self.commands = []
        self.removed = []
        self.used = set()
        self.active = False
        self.rootless = True

    def podman(self, *args):
        self.commands.append(args)

        if args[0] == "info":
            return "true\n" if self.rootless else "false\n"

        if args == ("ps", "--quiet"):
            return "active-container\n" if self.active else ""

        if args[:4] == ("ps", "--all", "--quiet", "--filter"):
            identifier = args[4].split("=", 1)[1]
            return "existing-container\n" if identifier in self.used else ""

        if args[:2] == ("image", "inspect"):
            return json.dumps([
                entry for entry in self.images
                if entry["Id"] == args[2]
            ])

        if args[:2] == ("rmi", "--no-prune"):
            self.removed.append(args[2])
            return "Removed image\n"

        raise AssertionError(f"Unexpected Podman command: {args}")

    def execute(self, apply=False):
        args = [
            "image-maintenance",
            "--history", str(self.history),
        ]

        if apply:
            args.append("--apply")

        with (
            patch("sys.argv", args),
            patch.object(M, "inventory", return_value=self.images),
            patch.object(M, "podman", side_effect=self.podman),
            patch.object(M.pwd, "getpwuid") as account,
        ):
            account.return_value.pw_name = "forgejo-runner"
            M.main()

    def test_dry_run_never_removes_images(self):
        self.execute()
        self.assertEqual(self.removed, [])

    def test_active_job_blocks_cleanup(self):
        self.active = True
        self.execute(apply=True)
        self.assertEqual(self.removed, [])

    def test_stopped_container_protects_image(self):
        self.used.add(f"{4:064x}")
        self.execute(apply=True)
        self.assertEqual(self.removed, [HISTORY[4]])

    def test_cleanup_never_forces_or_prunes(self):
        self.execute(apply=True)
        self.assertEqual(self.removed, HISTORY[3:])

        removals = [
            args for args in self.commands
            if args[0] == "rmi"
        ]

        self.assertEqual(
            removals,
            [("rmi", "--no-prune", ref) for ref in HISTORY[3:]],
        )

    def test_rootful_podman_rejected(self):
        self.rootless = False

        with self.assertRaises(ValueError):
            self.execute(apply=True)

        self.assertEqual(self.removed, [])


if __name__ == "__main__":
    unittest.main()

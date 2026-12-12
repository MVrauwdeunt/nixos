#!/usr/bin/env python3

import copy
import runpy
import unittest
from pathlib import Path

validate = runpy.run_path(
    str(Path(__file__).with_name("validate-release.py"))
)["validate"]

REVISION = "a" * 40

SYSTEM = {
    "derivation": "/nix/store/" + "0" * 32 + "-nixos-system-test.drv",
    "closure": "/nix/store/" + "1" * 32 + "-nixos-system-test",
}


class ReleaseValidationTests(unittest.TestCase):

    def setUp(self):
        self.expected = {"test": copy.deepcopy(SYSTEM)}

        self.manifest = {
            "schema": 1,
            "revision": REVISION,
            "status": "published",
            "timestamp": "2026-12-12T10:00:00Z",
            "publishedAt": "2026-12-12T10:05:00Z",
            "cache": "https://nix-cache.fiordland-gar.ts.net",
            "systems": copy.deepcopy(self.expected),
        }

    def check(self):
        return validate(
            self.manifest,
            self.expected,
            REVISION,
        )

    def test_valid_release(self):
        self.assertEqual(self.check(), ["test"])

    def test_unpublished_release(self):
        self.manifest["status"] = "built"
        with self.assertRaises(ValueError):
            self.check()

    def test_wrong_revision(self):
        self.manifest["revision"] = "b" * 40
        with self.assertRaises(ValueError):
            self.check()

    def test_wrong_cache(self):
        self.manifest["cache"] = "https://untrusted.invalid"
        with self.assertRaises(ValueError):
            self.check()

    def test_missing_host(self):
        self.manifest["systems"] = {}
        with self.assertRaises(ValueError):
            self.check()

    def test_unexpected_host(self):
        self.manifest["systems"]["unexpected"] = SYSTEM
        with self.assertRaises(ValueError):
            self.check()

    def test_wrong_derivation(self):
        self.manifest["systems"]["test"]["derivation"] += "-invalid.drv"
        with self.assertRaises(ValueError):
            self.check()

    def test_wrong_closure(self):
        self.manifest["systems"]["test"]["closure"] += "-invalid"
        with self.assertRaises(ValueError):
            self.check()

    def test_invalid_timestamp(self):
        self.manifest["publishedAt"] = "2026-12-11T10:00:00Z"
        with self.assertRaises(ValueError):
            self.check()

    def test_unsupported_schema(self):
        self.manifest["schema"] = 2
        with self.assertRaises(ValueError):
            self.check()


if __name__ == "__main__":
    unittest.main()

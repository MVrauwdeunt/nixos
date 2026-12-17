#!/usr/bin/env python3
"""Test host routing, shared modules and update-policy preservation."""

import unittest
from audit_common import load_module

G = load_module("renovate-host-rules.py")


class HostRulesTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "packageRules": [
                {
                    "addLabels": ["database"],
                    "matchPackageNames": ["docker.io/library/postgres"],
                },
                {
                    "groupName": "flake inputs",
                    "matchManagers": ["nix"],
                },
                {
                    "enabled": False,
                    "matchPackageNames": ["ghcr.io/floorlamp/allos"],
                },
            ],
            "automerge": False,
        }

        self.inventory = {
            "sif": {
                "modules": [
                    "modules/containers/unifi.nix",
                    "modules/containers/shared-app.nix",
                ],
            },
            "saga": {
                "modules": [
                    "modules/containers/mealie.nix",
                    "modules/containers/shared-app.nix",
                    "modules/containers/common.nix",
                ],
            },
        }

    def test_routing_and_exceptions(self):
        result = G.generate(self.config, self.inventory)

        self.assertEqual(
            result["packageRules"][:3],
            self.config["packageRules"],
        )

        self.assertFalse(result["automerge"])

        generated = result["packageRules"][3:]

        routes = {
            r["additionalBranchPrefix"]: r["matchFileNames"]
            for r in generated
            if "additionalBranchPrefix" in r
        }

        self.assertEqual(routes, {
            "sif/": ["modules/containers/unifi.nix"],
            "saga/": ["modules/containers/mealie.nix"],
            "shared-saga-sif/": [
                "modules/containers/shared-app.nix",
            ],
        })

        for rule in generated:
            if "groupName" in rule:
                self.assertEqual(
                    rule["matchUpdateTypes"],
                    ["minor", "patch", "digest"],
                )

                self.assertTrue(rule["groupSingleUpdates"])
                self.assertEqual(rule["automerge"], not rule["groupName"].startswith("Shared ("))

                self.assertIn(
                    "!docker.io/library/postgres",
                    rule["matchPackageNames"],
                )

                self.assertIn(
                    "!codeberg.org/forgejo/forgejo",
                    rule["matchPackageNames"],
                )

    def test_idempotent(self):
        result = G.generate(self.config, self.inventory)

        self.assertEqual(
            G.generate(result, self.inventory),
            result,
        )

    def test_moved_module(self):
        result = G.generate(self.config, self.inventory)

        self.inventory["sif"]["modules"].remove(
            "modules/containers/shared-app.nix"
        )

        updated = G.generate(result, self.inventory)

        self.assertFalse(any(
            r.get("additionalBranchPrefix") == "shared-saga-sif/"
            for r in updated["packageRules"]
        ))

    def test_empty_inventory(self):
        with self.assertRaises(ValueError):
            G.generate(self.config, {})

    def test_missing_database_policy(self):
        with self.assertRaises(ValueError):
            G.generate({"packageRules": []}, self.inventory)


if __name__ == "__main__":
    unittest.main()

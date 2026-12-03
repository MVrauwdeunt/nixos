#!/usr/bin/env python3
"""Test impact selection and fail-closed routing guards."""

import unittest
from unittest.mock import patch

from audit_common import load_module

P = load_module("plan-impact.py")

OLD = (
    b'  image = "docker.io/library/redis:7@sha256:'
    + b'a' * 64
    + b'";\n'
)

NEW = (
    OLD.replace(b':7@', b':8@')
    .replace(b'a' * 64, b'b' * 64)
)


class ImpactTests(unittest.TestCase):

    def test_pinned_update(self):
        self.assertTrue(P.pin_only(OLD, NEW))

    def test_repository_change(self):
        self.assertFalse(
            P.pin_only(
                OLD,
                NEW.replace(b'redis', b'valkey'),
            )
        )

    def test_config_change(self):
        self.assertFalse(
            P.pin_only(
                OLD,
                NEW + b'  enable = false;\n',
            )
        )

    def test_mutable_image(self):
        self.assertFalse(
            P.pin_only(
                OLD,
                b'  image = "docker.io/library/redis:8";\n',
            )
        )

    def test_scope_union(self):
        paths = [
            ("modules/containers/n8n.nix", True),
            ("modules/containers/paperless.nix", True),
        ]

        with patch.object(P, "changes", return_value=paths), \
             patch.object(
                 P, "git",
                 side_effect=[OLD, NEW, OLD, NEW],
             ):
            self.assertEqual(
                P.reviewed_changes("a", "b")[0],
                ["saga", "sif"],
            )

    def test_shared_module_falls_back(self):
        paths = [
            ("modules/containers/common.nix", True)
        ]

        with patch.object(P, "changes", return_value=paths):
            self.assertIsNone(
                P.reviewed_changes("a", "b")[0]
            )

    def test_added_module_falls_back(self):
        paths = [
            ("modules/containers/jellyfin.nix", False)
        ]

        with patch.object(P, "changes", return_value=paths):
            self.assertIsNone(
                P.reviewed_changes("a", "b")[0]
            )

    def test_ci_only_allowed_for_guard_not_candidate(self):
        paths = [
            ("ci/run-selective-pr-scan.py", False)
        ]

        with patch.object(P, "changes", return_value=paths):
            self.assertEqual(
                P.reviewed_changes(
                    "a", "b", allow_ci=True
                )[0],
                [],
            )

            self.assertIsNone(
                P.reviewed_changes("a", "b")[0]
            )

    def test_stale_routing_falls_back(self):
        with patch.object(P, "git", return_value=b""), \
             patch.object(
                 P, "reviewed_changes",
                 return_value=(None, "flake.lock"),
             ):
            self.assertIsNone(P.plan("a", "b")["hosts"])

    def test_valid_plan(self):
        with patch.object(P, "git", return_value=b""), \
             patch.object(
                 P, "reviewed_changes",
                 side_effect=[
                     ([], "ok"),
                     (["mimir"], "ok"),
                 ],
             ):
            self.assertEqual(
                P.plan("a", "b")["hosts"],
                ["mimir"],
            )


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Verify conservative NixOS generation retention."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]

plan = runpy.run_path(
    str(ROOT / "hosts/brokkr/nix-maintenance.py")
)["plan"]

NOW = datetime(2026, 12, 5, 12, tzinfo=timezone.utc)


def listing(current=10, ages=None):
    ages = ages if ages is not None else {
        n: 30 for n in range(1, 11)
    }

    return "\n".join(
        f"{n:4}   "
        f"{NOW - timedelta(days=age):%Y-%m-%d %H:%M:%S}"
        + ("   (current)" if n == current else "")
        for n, age in sorted(ages.items())
    )


class RetentionTests(unittest.TestCase):

    def test_old_generations_selected(self):
        self.assertEqual(
            plan(listing(), NOW),
            [1, 2, 3, 4],
        )

    def test_recent_generations_retained(self):
        ages = {n: 7 for n in range(1, 11)}
        self.assertEqual(plan(listing(10, ages), NOW), [])

    def test_minimum_five_rollback_generations(self):
        ages = {n: 90 for n in range(1, 7)}
        self.assertEqual(plan(listing(6, ages), NOW), [])

    def test_rollback_preserves_newer_generations(self):
        self.assertEqual(
            plan(listing(current=7), NOW),
            [1],
        )

    def test_protected_generations_retained(self):
        self.assertEqual(
            plan(listing(), NOW, protected={1, 3}),
            [2, 4],
        )

    def test_fourteen_day_boundary(self):
        ages = {n: 30 for n in range(1, 11)}
        ages[1] = 14
        self.assertEqual(
            plan(listing(10, ages), NOW),
            [2, 3, 4],
        )

    def test_empty_listing_rejected(self):
        with self.assertRaises(ValueError):
            plan("", NOW)

    def test_missing_current_rejected(self):
        with self.assertRaises(ValueError):
            plan(listing(current=None), NOW)

    def test_multiple_current_rejected(self):
        with self.assertRaises(ValueError):
            plan(listing() + "\n" + listing(11, {11: 30}), NOW)

    def test_duplicate_generation_rejected(self):
        with self.assertRaises(ValueError):
            plan(listing() + "\n" + listing(1, {1: 30}), NOW)

    def test_malformed_listing_rejected(self):
        with self.assertRaises(ValueError):
            plan(listing() + "\ninvalid entry", NOW)

    def test_future_timestamp_rejected(self):
        ages = {n: 30 for n in range(1, 11)}
        ages[1] = -1
        with self.assertRaises(ValueError):
            plan(listing(10, ages), NOW)


class SystemTargetTests(unittest.TestCase):

    def setUp(self):
        self.resolve = plan.__globals__["system_target"]
        self.env = {}

        name = "nixos-system-brokkr-test"

        self.native = Path("/nix/store/" + "a" * 32 + "-" + name)
        self.wrapper = Path(
            "/nix/store/" + "b" * 32 + "-activatable-" + name
        )
        self.other = Path("/nix/store/" + "c" * 32 + "-" + name)

        resolver = patch.object(
            Path, "resolve",
            lambda path, strict=False: path,
        )
        resolver.start()
        self.addCleanup(resolver.stop)

    def test_native_system(self):
        with patch("subprocess.check_output") as query:
            self.assertEqual(
                self.resolve(self.native, self.env),
                self.native,
            )
            query.assert_not_called()

    def test_deploy_rs_wrapper(self):
        with patch(
            "subprocess.check_output",
            return_value=str(self.native) + "\n",
        ):
            self.assertEqual(
                self.resolve(self.wrapper, self.env),
                self.native,
            )

    def test_missing_system_reference(self):
        with patch(
            "subprocess.check_output",
            return_value="",
        ):
            with self.assertRaises(ValueError):
                self.resolve(self.wrapper, self.env)

    def test_ambiguous_system_reference(self):
        with patch(
            "subprocess.check_output",
            return_value=f"{self.native}\n{self.other}\n",
        ):
            with self.assertRaises(ValueError):
                self.resolve(self.wrapper, self.env)

    def test_unknown_profile_rejected(self):
        unknown = Path("/nix/store/aaaaaaaa-unknown-profile")
        with self.assertRaises(ValueError):
            self.resolve(unknown, self.env)

    def test_wrong_system_reference_rejected(self):
        wrong = "/nix/store/aaaaaaaa-nixos-system-sif-test"

        with patch(
            "subprocess.check_output",
            return_value=wrong + "\n",
        ):
            with self.assertRaises(ValueError):
                self.resolve(self.wrapper, self.env)


if __name__ == "__main__":
    unittest.main()

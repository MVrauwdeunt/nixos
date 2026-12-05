#!/usr/bin/env python3
"""Verify conservative NixOS generation retention."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import runpy
import unittest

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


if __name__ == "__main__":
    unittest.main()

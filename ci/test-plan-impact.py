#!/usr/bin/env python3
"""Test automatic impact routing and conservative fallbacks."""

import copy
import subprocess
import unittest
from unittest.mock import patch

from audit_common import load_module

P = load_module("plan-impact.py")

N8N = "modules/containers/n8n.nix"
PAPERLESS = "modules/containers/paperless.nix"

OLD = "docker.io/library/postgres:16@sha256:" + "a" * 64
NEW = "docker.io/library/postgres:17@sha256:" + "b" * 64


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.before = {
            "sif": {
                "modules": [N8N],
                "images": {"db": OLD},
            },
            "saga": {
                "modules": [PAPERLESS],
                "images": {"db": OLD},
            },
            "vili": {
                "modules": ["modules/hermes-agent.nix"],
                "images": {},
            },
        }

        self.after = copy.deepcopy(self.before)
        self.after["sif"]["images"]["db"] = NEW
        self.pins = {N8N: {(OLD, NEW)}}

    def select(self):
        return P.select(self.pins, self.before, self.after)

    def test_single_host(self):
        self.assertEqual(self.select(), ["sif"])

    def test_multiple_modules(self):
        self.pins[PAPERLESS] = {(OLD, NEW)}
        self.after["saga"]["images"]["db"] = NEW
        self.assertEqual(self.select(), ["saga", "sif"])

    def test_module_on_multiple_hosts(self):
        for inventory in (self.before, self.after):
            inventory["saga"]["modules"].append(N8N)

        self.after["saga"]["images"]["db"] = NEW
        self.assertEqual(self.select(), ["saga", "sif"])

    def test_missing_owner(self):
        self.pins = {
            "modules/containers/unknown.nix": {(OLD, NEW)}
        }

        with self.assertRaises(ValueError):
            self.select()

    def test_missing_oci_change(self):
        self.after = copy.deepcopy(self.before)

        with self.assertRaises(ValueError):
            self.select()

    def test_unexpected_oci_change(self):
        self.after["saga"]["images"]["db"] = NEW

        with self.assertRaises(ValueError):
            self.select()

    def test_changed_modulegraph(self):
        self.after["vili"]["modules"].append(N8N)

        with self.assertRaises(ValueError):
            self.select()

    def test_added_host(self):
        self.after["extra"] = copy.deepcopy(self.after["vili"])

        with self.assertRaises(ValueError):
            self.select()

    def test_added_container(self):
        self.after["sif"]["images"]["extra"] = NEW

        with self.assertRaises(ValueError):
            self.select()

    def test_valid_plan(self):
        with patch.object(P, "git", return_value=b"revision"), \
             patch.object(P, "pin_changes", return_value=self.pins), \
             patch.object(P, "inventory", side_effect=[self.before, self.after]):
            self.assertEqual(P.plan("base", "head")["hosts"], ["sif"])

    def test_timeout_falls_back(self):
        with patch.object(P, "git", return_value=b"revision"), \
             patch.object(P, "pin_changes", return_value=self.pins), \
             patch.object(P, "inventory", side_effect=subprocess.TimeoutExpired("nix", 180)):
            self.assertIsNone(P.plan("base", "head")["hosts"])

    def test_shared_module_falls_back(self):
        with patch.object(P, "git", return_value=b"revision"), \
             patch.object(P, "changes", return_value=[
                 ("modules/containers/common.nix", True)
             ]):
            self.assertIsNone(P.plan("base", "head")["hosts"])

    def test_lock_change_falls_back(self):
        with patch.object(P, "git", return_value=b"revision"), \
             patch.object(P, "changes", return_value=[
                 ("flake.lock", True)
             ]):
            self.assertIsNone(P.plan("base", "head")["hosts"])

    def test_pin_extraction(self):
        old = f'  image = "{OLD}";\n'.encode()
        new = f'  image = "{NEW}";\n'.encode()

        with patch.object(P, "changes", return_value=[(N8N, True)]), \
             patch.object(P, "git", side_effect=[old, new]):
            self.assertEqual(
                P.pin_changes("base", "head"),
                self.pins,
            )

    def test_non_pin_change_rejected(self):
        old = f'  image = "{OLD}";\n'.encode()
        new = f'  image = "{NEW}";\n  enable = false;\n'.encode()

        with patch.object(P, "changes", return_value=[(N8N, True)]), \
             patch.object(P, "git", side_effect=[old, new]):
            with self.assertRaises(ValueError):
                P.pin_changes("base", "head")


PIN_OLD = (
    b'  image = "docker.io/library/redis:7@sha256:'
    + b'a' * 64
    + b'";\n'
)

PIN_NEW = (
    PIN_OLD.replace(b':7@', b':8@')
    .replace(b'a' * 64, b'b' * 64)
)


class PinTests(unittest.TestCase):
    def test_pinned_update(self):
        self.assertTrue(P.pin_only(PIN_OLD, PIN_NEW))

    def test_repository_change(self):
        self.assertFalse(
            P.pin_only(
                PIN_OLD,
                PIN_NEW.replace(b'redis', b'valkey'),
            )
        )

    def test_config_change(self):
        self.assertFalse(
            P.pin_only(
                PIN_OLD,
                PIN_NEW + b'  enable = false;\n',
            )
        )

    def test_mutable_image(self):
        self.assertFalse(
            P.pin_only(
                PIN_OLD,
                b'  image = "docker.io/library/redis:8";\n',
            )
        )


if __name__ == "__main__":
    unittest.main()

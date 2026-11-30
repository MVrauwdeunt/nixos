#!/usr/bin/env python3
"""Unit tests for container image pairing."""

import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).with_name(
    "pair-container-images.py"
)

SPEC = importlib.util.spec_from_file_location(
    "pair_container_images",
    SCRIPT,
)

pairing = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pairing)


def image(
    repository="docker.io/example/app",
    tag="1.0",
    digest="a",
):
    """Generate an immutable image reference."""

    return (
        f"{repository}:{tag}"
        f"@sha256:{digest * 64}"
    )


class ImagePairingTests(unittest.TestCase):

    def test_unchanged_image(self):
        current = image()

        result = pairing.pair_images(
            {current},
            {current},
        )

        self.assertEqual(
            result["summary"]["unchanged"],
            1,
        )
        self.assertEqual(result["scan_images"], [])

    def test_tag_update(self):
        old = image(tag="1.0", digest="a")
        new = image(tag="2.0", digest="b")

        result = pairing.pair_images(
            {old},
            {new},
        )

        self.assertEqual(
            result["summary"]["updated"],
            1,
        )

        self.assertEqual(
            set(result["scan_images"]),
            {old, new},
        )

    def test_digest_update(self):
        old = image(digest="a")
        new = image(digest="b")

        result = pairing.pair_images(
            {old},
            {new},
        )

        self.assertEqual(
            result["summary"]["updated"],
            1,
        )

    def test_added_image(self):
        new = image()

        result = pairing.pair_images(
            set(),
            {new},
        )

        self.assertEqual(
            result["summary"]["added"],
            1,
        )

        self.assertEqual(
            result["scan_images"],
            [new],
        )

    def test_removed_image(self):
        old = image()

        result = pairing.pair_images(
            {old},
            set(),
        )

        self.assertEqual(
            result["summary"]["removed"],
            1,
        )

        self.assertEqual(
            result["scan_images"],
            [],
        )

    def test_floating_tag_update(self):
        old = "docker.io/example/app:1.0"
        new = "docker.io/example/app:2.0"

        result = pairing.pair_images(
            {old},
            {new},
        )

        self.assertEqual(
            result["summary"]["unresolved"],
            1,
        )

        self.assertEqual(
            result["scan_images"],
            [new],
        )

    def test_unchanged_floating_tag(self):
        current = "docker.io/example/app:latest"

        result = pairing.pair_images(
            {current},
            {current},
        )

        self.assertEqual(
            result["summary"]["unresolved"],
            1,
        )

        self.assertEqual(
            result["scan_images"],
            [],
        )

    def test_floating_to_pinned(self):
        old = "docker.io/example/app:1.0"
        new = image()

        result = pairing.pair_images(
            {old},
            {new},
        )

        self.assertEqual(
            result["summary"]["unresolved"],
            1,
        )

        self.assertEqual(
            result["scan_images"],
            [new],
        )

    def test_multiple_possible_baselines(self):
        old_a = image(tag="1.0", digest="a")
        old_b = image(tag="2.0", digest="b")
        new = image(tag="3.0", digest="c")

        result = pairing.pair_images(
            {old_a, old_b},
            {new},
        )

        self.assertEqual(
            result["summary"]["ambiguous"],
            1,
        )

        self.assertEqual(
            result["summary"]["updated"],
            0,
        )

        self.assertEqual(
            result["scan_images"],
            [new],
        )

    def test_multiple_versions_with_retained_image(self):
        retained = image(tag="1.0", digest="a")
        old = image(tag="2.0", digest="b")
        new = image(tag="3.0", digest="c")

        result = pairing.pair_images(
            {retained, old},
            {retained, new},
        )

        self.assertEqual(
            result["summary"]["unchanged"],
            1,
        )

        self.assertEqual(
            result["summary"]["ambiguous"],
            1,
        )

    def test_registry_migration(self):
        old = image(
            repository="docker.io/example/app",
        )

        new = image(
            repository="ghcr.io/example/app",
        )

        result = pairing.pair_images(
            {old},
            {new},
        )

        self.assertEqual(
            result["summary"]["updated"],
            0,
        )

        self.assertEqual(
            result["summary"]["added"],
            1,
        )

        self.assertEqual(
            result["summary"]["removed"],
            1,
        )

    def test_registry_port(self):
        reference = image(
            repository="registry.example.com:5000/app",
        )

        self.assertEqual(
            pairing.repository_name(reference),
            "registry.example.com:5000/app",
        )

    def test_empty_inventories(self):
        result = pairing.pair_images(
            set(),
            set(),
        )

        self.assertEqual(result["entries"], [])
        self.assertEqual(result["scan_images"], [])

    def test_deterministic_output(self):
        first = image(
            repository="docker.io/example/first",
        )

        second = image(
            repository="docker.io/example/second",
        )

        result_a = pairing.pair_images(
            [],
            [first, second],
        )

        result_b = pairing.pair_images(
            [],
            [second, first],
        )

        self.assertEqual(result_a, result_b)

    def test_duplicate_references(self):
        current = image()

        result = pairing.pair_images(
            [],
            [current, current],
        )

        self.assertEqual(
            result["summary"]["added"],
            1,
        )

        self.assertEqual(
            result["scan_images"],
            [current],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
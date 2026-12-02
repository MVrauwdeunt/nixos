#!/usr/bin/env python3
"""Tests for CycloneDX dependency normalization."""

import json
import unittest
from copy import deepcopy

from sbom_normalizer import normalize, normalize_bytes


class NormalizerTests(unittest.TestCase):

    def test_missing_dependencies(self):
        bom = {"bomFormat": "CycloneDX"}
        self.assertEqual(normalize(bom), bom)

    def test_empty_dependencies(self):
        bom = {"dependencies": []}
        self.assertEqual(normalize(bom), bom)

    def test_unique_dependencies(self):
        bom = {
            "dependencies": [
                {"ref": "a", "dependsOn": ["b", "c"]},
                {"ref": "b", "dependsOn": []},
            ]
        }
        self.assertEqual(normalize(bom), bom)

    def test_duplicate_edges(self):
        bom = {
            "dependencies": [
                {"ref": "a", "dependsOn": ["b", "c", "b"]}
            ]
        }
        self.assertEqual(
            normalize(bom)["dependencies"][0]["dependsOn"],
            ["b", "c"],
        )

    def test_duplicate_objects(self):
        dep = {"ref": "a", "dependsOn": ["b"]}
        bom = {"dependencies": [dep, deepcopy(dep)]}

        self.assertEqual(
            normalize(bom)["dependencies"],
            [dep],
        )

    def test_duplicates_after_normalization(self):
        bom = {
            "dependencies": [
                {"ref": "a", "dependsOn": ["b", "b"]},
                {"ref": "a", "dependsOn": ["b"]},
            ]
        }
        self.assertEqual(
            normalize(bom)["dependencies"],
            [{"ref": "a", "dependsOn": ["b"]}],
        )

    def test_distinct_objects_preserved(self):
        bom = {
            "dependencies": [
                {"ref": "a", "dependsOn": ["b"]},
                {"ref": "a", "dependsOn": ["c"]},
            ]
        }
        self.assertEqual(normalize(bom), bom)

    def test_additional_fields_preserved(self):
        bom = {
            "dependencies": [
                {
                    "ref": "a",
                    "dependsOn": ["b", "b"],
                    "provides": ["service"],
                }
            ]
        }
        self.assertEqual(
            normalize(bom)["dependencies"][0]["provides"],
            ["service"],
        )

    def test_components_preserved(self):
        bom = {
            "components": [{"name": "example"}],
            "dependencies": [
                {"ref": "a", "dependsOn": ["b", "b"]}
            ],
        }
        self.assertEqual(
            normalize(bom)["components"],
            bom["components"],
        )

    def test_duplicate_components(self):
        component = {"bom-ref": "a", "name": "example"}
        bom = {"components": [component, deepcopy(component)]}
        original = deepcopy(bom)
        self.assertEqual(normalize(bom)["components"], [component])
        self.assertEqual(bom, original)

    def test_distinct_components_preserved(self):
        a = {"bom-ref": "a", "purl": "pkg:npm/example@1.0"}
        b = {**a, "bom-ref": "b"}
        c = {**a, "properties": [{"name": "path", "value": "/other"}]}
        bom = {"components": [a, b, c]}
        self.assertEqual(normalize(bom), bom)

    def test_components_and_dependencies(self):
        component = {"bom-ref": "a", "name": "example"}
        bom = {
            "components": [component, deepcopy(component)],
            "dependencies": [{"ref": "root", "dependsOn": ["a", "a"]}],
        }
        result = normalize(bom)
        self.assertEqual(result["components"], [component])
        self.assertEqual(
            result["dependencies"],
            [{"ref": "root", "dependsOn": ["a"]}],
        )
        self.assertEqual(normalize(result), result)

    def test_unchanged_component_bytes(self):
        raw = b'{ "components": [{"name": "example"}] }\n'
        self.assertEqual(normalize_bytes(raw), raw)

    def test_invalid_components(self):
        with self.assertRaises(ValueError):
            normalize({"components": {}})

    def test_invalid_component_object(self):
        with self.assertRaises(ValueError):
            normalize({"components": ["invalid"]})

    def test_original_not_modified(self):
        bom = {
            "dependencies": [
                {"ref": "a", "dependsOn": ["b", "b"]}
            ]
        }
        original = deepcopy(bom)
        normalize(bom)
        self.assertEqual(bom, original)

    def test_idempotency(self):
        bom = {
            "dependencies": [
                {"ref": "a", "dependsOn": ["b", "b"]},
                {"ref": "a", "dependsOn": ["b"]},
            ]
        }
        result = normalize(bom)
        self.assertEqual(normalize(result), result)

    def test_graph_preserved(self):
        bom = {
            "dependencies": [
                {"ref": "a", "dependsOn": ["b", "b", "c"]},
                {"ref": "a", "dependsOn": ["b", "c"]},
                {"ref": "b", "dependsOn": []},
            ]
        }

        def graph(document):
            refs = {
                dep["ref"]
                for dep in document["dependencies"]
            }
            edges = {
                (dep["ref"], target)
                for dep in document["dependencies"]
                for target in dep.get("dependsOn", [])
            }
            return refs, edges

        self.assertEqual(
            graph(bom),
            graph(normalize(bom)),
        )

    def test_unchanged_bytes(self):
        raw = b'{ "dependencies": [] }\n'
        self.assertEqual(normalize_bytes(raw), raw)

    def test_normalized_bytes(self):
        raw = json.dumps({
            "dependencies": [
                {"ref": "a", "dependsOn": ["b", "b"]}
            ]
        }).encode()

        result = normalize_bytes(raw)

        self.assertNotEqual(result, raw)
        self.assertEqual(
            json.loads(result)["dependencies"],
            [{"ref": "a", "dependsOn": ["b"]}],
        )
        self.assertEqual(normalize_bytes(result), result)

    def test_invalid_bom(self):
        with self.assertRaises(ValueError):
            normalize([])

    def test_invalid_dependencies(self):
        with self.assertRaises(ValueError):
            normalize({"dependencies": {}})

    def test_invalid_dependency_object(self):
        with self.assertRaises(ValueError):
            normalize({"dependencies": ["invalid"]})

    def test_invalid_reference(self):
        with self.assertRaises(ValueError):
            normalize({"dependencies": [{"ref": 123}]})

    def test_invalid_depends_on(self):
        with self.assertRaises(ValueError):
            normalize({
                "dependencies": [
                    {"ref": "a", "dependsOn": "b"}
                ]
            })

    def test_invalid_target(self):
        with self.assertRaises(ValueError):
            normalize({
                "dependencies": [
                    {"ref": "a", "dependsOn": [123]}
                ]
            })


if __name__ == "__main__":
    unittest.main()

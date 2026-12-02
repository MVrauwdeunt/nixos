#!/usr/bin/env python3
"""Normalize redundant CycloneDX component and dependency entries."""

import argparse
import json
from copy import deepcopy
from pathlib import Path


def normalize(bom):
    if not isinstance(bom, dict):
        raise ValueError("Expected a BOM object")

    result = deepcopy(bom)

    if "components" in result:
        if not isinstance(result["components"], list):
            raise ValueError("Expected a components array")

        seen_components = set()
        components = []

        for component in result["components"]:
            if not isinstance(component, dict):
                raise ValueError("Expected a component object")

            # Preserve distinct component occurrences and all metadata.
            key = json.dumps(component, sort_keys=True)

            if key not in seen_components:
                seen_components.add(key)
                components.append(component)

        result["components"] = components

    if "dependencies" not in result:
        return result

    if not isinstance(result["dependencies"], list):
        raise ValueError("Expected a dependencies array")

    seen = set()
    dependencies = []

    for dep in result["dependencies"]:
        if not isinstance(dep, dict):
            raise ValueError("Expected a dependency object")

        if not isinstance(dep.get("ref"), str):
            raise ValueError("Invalid dependency reference")

        if "dependsOn" in dep:
            targets = dep["dependsOn"]

            if not isinstance(targets, list) or not all(
                isinstance(target, str) for target in targets
            ):
                raise ValueError("Invalid dependsOn array")

            dep["dependsOn"] = list(dict.fromkeys(targets))

        # Remove only structurally identical dependency objects.
        key = json.dumps(dep, sort_keys=True)

        if key not in seen:
            seen.add(key)
            dependencies.append(dep)

    result["dependencies"] = dependencies

    return result


def normalize_bytes(raw):
    original = json.loads(raw)
    normalized = normalize(original)

    # Preserve the original document when no changes are needed.
    if original == normalized:
        return raw

    return (
        json.dumps(
            normalized,
            ensure_ascii=False,
            separators=(",", ":"),
        ) + "\n"
    ).encode("utf-8")


def main():
    parser = argparse.ArgumentParser(
        description="Normalize CycloneDX components and dependencies"
    )

    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    raw = args.input.read_bytes()
    normalized = normalize_bytes(raw)

    args.output.write_bytes(normalized)

    if raw != normalized:
        print("Duplicate component or dependency entries normalized")
    else:
        print("No normalization required")


if __name__ == "__main__":
    main()

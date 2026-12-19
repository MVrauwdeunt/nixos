#!/usr/bin/env python3
"""Generate Renovate package rules from the evaluated NixOS module graph."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "Generated host routing: "
MODULE = re.compile(r"modules/containers/[a-z0-9-]+\.nix")

SHARED = {
    "modules/containers/common.nix",
    "modules/containers/podman-compose.nix",
}

CRITICAL = {
    "ghcr.io/lemker/unifi-os-server",
    "codeberg.org/forgejo/forgejo",
    "docker.io/library/caddy",
    "ghcr.io/authelia/authelia",
    "docker.io/qmcgaw/gluetun",
}


def generate(config, inventory):
    rules = [
        r for r in config["packageRules"]
        if not r.get("description", "").startswith(PREFIX)
    ]

    database = set()
    for rule in rules:
        if "database" in rule.get("addLabels", []):
            database.update(rule["matchPackageNames"])

    if not database:
        raise ValueError("Database exclusion policy missing")

    if not all(re.fullmatch(r"[a-z0-9._/-]+", p) for p in database):
        raise ValueError("Database policy must contain exact package names")

    if not isinstance(inventory, dict) or not inventory:
        raise ValueError("Empty or invalid host inventory")

    owners = defaultdict(set)

    for host, data in inventory.items():
        if not re.fullmatch(r"[a-z][a-z0-9-]*", host):
            raise ValueError(f"Invalid host name: {host}")

        modules = data["modules"]

        if not isinstance(modules, list) or not modules:
            raise ValueError(f"Invalid modules for {host}")

        for path in modules:
            if MODULE.fullmatch(path) and path not in SHARED:
                owners[path].add(host)

    if not owners:
        raise ValueError("No container module owners found")

    grouped = defaultdict(list)

    for path, names in owners.items():
        grouped[tuple(sorted(names))].append(path)

    for names, paths in sorted(grouped.items()):
        scope = (
            names[0]
            if len(names) == 1
            else "shared-" + "-".join(names)
        )

        title = (
            names[0].capitalize()
            if len(names) == 1
            else "Shared (" + ", ".join(names) + ")"
        )

        match = {
            "matchManagers": ["custom.regex"],
            "matchDatasources": ["docker"],
            "matchFileNames": sorted(paths),
        }

        rules.append({
            "description": PREFIX + scope + " branch scope",
            **match,
            "additionalBranchPrefix": scope + "/",
        })

        rules.append({
            "description": PREFIX + scope + " regular updates",
            **match,
            "matchPackageNames": [
                "!" + p for p in sorted(database | CRITICAL)
            ],
            "matchUpdateTypes": ["minor", "patch", "digest"],
            "groupName": title + " container updates",
            "groupSlug": "container-updates",
            "groupSingleUpdates": True,
            "automerge": len(names) == 1,
        })

    return {**config, "packageRules": rules}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", default="HEAD")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    path = ROOT / "renovate.json"
    config = json.loads(path.read_text())

    inventory = json.loads(subprocess.check_output(
        [
            "bash",
            str(ROOT / "ci/list-host-dependencies.sh"),
            args.revision,
        ],
        cwd=ROOT,
        timeout=600,
    ))

    result = generate(config, inventory)

    if args.check:
        if config != result:
            raise SystemExit(
                "Renovate host rules stale: "
                "run python3 ci/renovate-host-rules.py"
            )

        print("Renovate host rules are current")

    else:
        path.write_text(json.dumps(result, indent=2) + "\n")

        for rule in result["packageRules"]:
            if (
                rule.get("description", "").startswith(PREFIX)
                and "groupName" in rule
            ):
                print(
                    f'{rule["groupName"]}: '
                    f'{len(rule["matchFileNames"])} modules'
                )


if __name__ == "__main__":
    main()

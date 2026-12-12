#!/usr/bin/env python3

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

CACHE_URL = "https://nix-cache.fiordland-gar.ts.net"

REVISION = re.compile(r"[0-9a-f]{40}")
HOST = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
STORE_PATH = re.compile(
    r"/nix/store/[0123456789abcdfghijklmnpqrsvwxyz]{32}-[^/\s]+"
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse_timestamp(value):
    timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(timestamp.tzinfo is not None, "Timestamp has no timezone")
    return timestamp


def validate(manifest, expected, revision):
    require(REVISION.fullmatch(revision), "Invalid Git revision")
    require(manifest.get("schema") == 1, "Unsupported manifest schema")
    require(manifest.get("revision") == revision, "Revision mismatch")
    require(manifest.get("status") == "published", "Release not published")
    require(manifest.get("cache") == CACHE_URL, "Unexpected cache URL")

    built = parse_timestamp(manifest["timestamp"])
    published = parse_timestamp(manifest["publishedAt"])

    require(published >= built, "Invalid publication timestamp")

    systems = manifest.get("systems")

    require(isinstance(systems, dict) and systems,
            "Missing system inventory")

    require(isinstance(expected, dict) and expected,
            "Missing expected system inventory")

    require(set(systems) == set(expected),
            "System inventory mismatch")

    for host, result in systems.items():
        require(HOST.fullmatch(host), f"Invalid hostname: {host}")

        drv = result["derivation"]
        closure = result["closure"]

        require(STORE_PATH.fullmatch(drv) and drv.endswith(".drv"),
                f"Invalid derivation for {host}")

        require(STORE_PATH.fullmatch(closure) and not closure.endswith(".drv"),
                f"Invalid closure for {host}")

        require(drv == expected[host]["derivation"],
                f"Derivation mismatch for {host}")

        require(closure == expected[host]["closure"],
                f"Closure mismatch for {host}")

    return sorted(systems)


def main():
    parser = argparse.ArgumentParser(
        description="Validate a published Asgard release"
    )

    parser.add_argument("--revision", required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--expected", type=Path, required=True)

    args = parser.parse_args()

    try:
        manifest = json.loads(args.manifest.read_text())
        expected = json.loads(args.expected.read_text())

        hosts = validate(manifest, expected, args.revision)

        for host in hosts:
            print(f"PASS: {host}")

        print(f"PASS: Release {args.revision} validated")

    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())

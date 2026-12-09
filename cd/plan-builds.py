#!/usr/bin/env python3
"""Plan builds from validated managed-system derivation maps."""

import argparse
import json
import re
import sys
from pathlib import Path

HOST = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
DRV = re.compile(r"/nix/store/[0123456789abcdfghijklmnpqrsvwxyz]{32}-[^/\s]+\.drv")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def load_map(path):
    data = json.loads(path.read_text(), object_pairs_hook=unique_object)
    if not isinstance(data, dict) or not data:
        raise ValueError(f"{path}: expected a non-empty host map")
    for host, drv in data.items():
        if not HOST.fullmatch(host) or not isinstance(drv, str) or not DRV.fullmatch(drv):
            raise ValueError(f"{path}: invalid host or derivation: {host}")
    return data


def plan(previous, candidate):
    added = sorted(candidate.keys() - previous.keys())
    removed = sorted(previous.keys() - candidate.keys())
    shared = previous.keys() & candidate.keys()
    changed = sorted(h for h in shared if previous[h] != candidate[h])
    unchanged = sorted(h for h in shared if previous[h] == candidate[h])
    return {
        "added": added,
        "removed": removed,
        "changed": changed,
        "unchanged": unchanged,
        "build": sorted(added + changed),
        "reuse_candidates": unchanged,
        "blocked": bool(removed),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--previous", type=Path)
    args = parser.parse_args()
    try:
        previous = load_map(args.previous) if args.previous is not None else {}
        candidate = load_map(args.candidate)
        result = plan(previous, candidate)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 2 if result["blocked"] else 0


if __name__ == "__main__":
    sys.exit(main())

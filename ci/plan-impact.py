#!/usr/bin/env python3
"""Propose a conservative impact scope from both committed inventories."""

import argparse
import json
from pathlib import Path
import re
import subprocess


PIN = re.compile(
    rb'"((?:docker\.io|ghcr\.io|lscr\.io|codeberg\.org|'
    rb'docker\.stirlingpdf\.com)/[a-zA-Z0-9._/-]+)'
    rb':[a-zA-Z0-9._-]+@sha256:[0-9a-f]{64}"'
)


def git(*args):
    return subprocess.check_output(["git", *args])


def pin_only(before, after):
    return (
        before != after
        and PIN.search(before) is not None
        and PIN.split(before) == PIN.split(after)
    )


def changes(base, head):
    raw = git(
        "diff", "--raw", "--no-renames", "-z",
        base, head, "--"
    )

    fields = raw.split(b"\0")

    if fields.pop() != b"" or len(fields) % 2:
        raise ValueError("Invalid Git diff")

    for metadata, path in zip(fields[::2], fields[1::2]):
        old_mode, new_mode, _, _, status = metadata.split()

        regular = (
            old_mode == b":100644"
            and new_mode == b"100644"
        )

        yield path.decode("utf-8"), status == b"M" and regular

MODULE = re.compile(r"modules/containers/[a-z0-9-]+\.nix")

SHARED = {
    "modules/containers/common.nix",
    "modules/containers/podman-compose.nix",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pin_changes(base, head):
    result = {}

    for path, regular in changes(base, head):
        require(
            regular and MODULE.fullmatch(path)
            and path not in SHARED,
            f"Unsupported change: {path}",
        )

        before = git("show", f"{base}:{path}")
        after = git("show", f"{head}:{path}")

        require(
            pin_only(before, after),
            f"Non-pin change: {path}",
        )

        pairs = {
            (
                old.group()[1:-1].decode(),
                new.group()[1:-1].decode(),
            )
            for old, new in zip(
                PIN.finditer(before),
                PIN.finditer(after),
            )
            if old.group() != new.group()
        }

        require(pairs, f"No changed pins: {path}")
        result[path] = pairs

    require(result, "No eligible image changes")
    return result


def inventory(revision):
    script = Path(__file__).with_name(
        "list-host-dependencies.sh"
    )

    result = json.loads(subprocess.check_output(
        ["bash", str(script), revision],
        timeout=180,
    ))

    require(
        isinstance(result, dict) and result,
        "Empty host inventory",
    )

    for host, data in result.items():
        require(
            re.fullmatch(r"[a-z][a-z0-9-]*", host),
            "Invalid host name",
        )

        require(
            isinstance(data, dict),
            f"Invalid inventory: {host}",
        )

        modules = data["modules"]
        images = data["images"]

        require(
            isinstance(modules, list) and modules
            and all(isinstance(m, str) and m for m in modules),
            f"Invalid modulegraph: {host}",
        )

        require(
            isinstance(images, dict)
            and all(
                isinstance(i, str) and i
                for i in images.values()
            ),
            f"Invalid OCI inventory: {host}",
        )

    return result


def select(pins, before, after):
    require(
        before.keys() == after.keys(),
        "Host inventory changed",
    )

    expected = {host: set() for host in before}

    for host in before:
        require(
            before[host]["modules"] == after[host]["modules"],
            f"Modulegraph changed: {host}",
        )

    for path, pairs in pins.items():
        owners = [
            host for host in before
            if path in before[host]["modules"]
        ]

        require(owners, f"No module owner: {path}")

        for host in owners:
            expected[host].update(pairs)

    selected = []

    for host in sorted(before):
        old = before[host]["images"]
        new = after[host]["images"]

        require(
            old.keys() == new.keys(),
            f"Container inventory changed: {host}",
        )

        observed = {
            (old[k], new[k])
            for k in old
            if old[k] != new[k]
        }

        require(
            observed == expected[host],
            f"OCI changes do not match module routing: {host}",
        )

        if observed:
            selected.append(host)

    require(selected, "No affected OCI hosts")
    return selected


def plan(base, head):
    try:
        base = git(
            "rev-parse", "--verify", f"{base}^{{commit}}"
        ).decode().strip()

        head = git(
            "rev-parse", "--verify", f"{head}^{{commit}}"
        ).decode().strip()

        git("merge-base", "--is-ancestor", base, head)

        pins = pin_changes(base, head)

        return {
            "hosts": select(
                pins,
                inventory(base),
                inventory(head),
            ),
            "reason": "Modulegraph and effective OCI changes agree",
        }

    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        subprocess.SubprocessError,
    ) as exc:
        return {
            "hosts": None,
            "reason": f"Full evaluation required: {exc}",
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("head")
    args = parser.parse_args()

    print(json.dumps(plan(args.base, args.head)))

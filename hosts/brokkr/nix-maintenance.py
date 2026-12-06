#!/usr/bin/env python3
"""Conservative retention for the Brokkr system profile."""

import argparse
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import re
import subprocess

PROFILE = Path("/nix/var/nix/profiles/system")

ROW = re.compile(
    r"^\s*(\d+)\s+"
    r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})"
    r"(?:\s+(\(current\)))?\s*$"
)


def plan(text, now, protected=()):
    generations = {}
    current = []

    for line in text.splitlines():
        if not line.strip():
            continue

        match = ROW.fullmatch(line)

        if not match:
            raise ValueError(f"Unexpected generation entry: {line!r}")

        number = int(match[1])

        if number in generations:
            raise ValueError("Duplicate generation")

        created = datetime.strptime(
            match[2], "%Y-%m-%d %H:%M:%S"
        ).replace(tzinfo=timezone.utc)

        if created > now:
            raise ValueError("Future generation timestamp")

        generations[number] = created

        if match[3]:
            current.append(number)

    if len(current) != 1:
        raise ValueError("Expected exactly one current generation")

    active = current[0]

    # Retain at least five generations preceding the current one.
    previous = sorted(
        (n for n in generations if n < active),
        reverse=True,
    )

    keep = set(previous[:5]) | set(protected)
    cutoff = now - timedelta(days=14)

    return sorted(
        n for n, created in generations.items()
        if n < active and n not in keep and created < cutoff
    )


def system_target(path, env):
    """Resolve native NixOS systems and deploy-rs wrappers."""
    target = path.resolve(strict=True)
    name = target.name.split("-", 1)[1]

    if name.startswith("nixos-system-"):
        return target

    if not name.startswith("activatable-nixos-system-"):
        raise ValueError(f"Unknown system profile: {target}")

    expected = name.removeprefix("activatable-")

    references = subprocess.check_output(
        ["nix-store", "--query", "--references", str(target)],
        env=env,
        text=True,
    )

    matches = {
        Path(ref)
        for ref in references.splitlines()
        if Path(ref).parent == Path("/nix/store")
        and Path(ref).name.split("-", 1)[-1] == expected
    }

    if len(matches) != 1:
        raise ValueError(
            f"Cannot identify underlying NixOS system: {target}"
        )

    return matches.pop().resolve(strict=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    env = dict(os.environ, LC_ALL="C", TZ="UTC")
    command = ["nix-env", "--profile", str(PROFILE)]

    listing = subprocess.check_output(
        command + ["--list-generations"],
        env=env,
        text=True,
    )

    running = Path("/run/current-system").resolve(strict=True)
    booted = Path("/run/booted-system").resolve(strict=True)

    profile_target = PROFILE.resolve(strict=True)
    if system_target(PROFILE, env) != running:
        raise RuntimeError(
            "System activation or rollback in progress; "
            "refusing maintenance"
        )

    # Protect both running and booted system closures.
    protected = set()

    for path in PROFILE.parent.glob("system-*-link"):
        match = re.fullmatch(r"system-(\d+)-link", path.name)

        if match and system_target(path, env) in (running, booted):
            protected.add(int(match[1]))

    candidates = plan(
        listing,
        datetime.now(timezone.utc),
        protected,
    )

    print("Generations eligible for deletion:", candidates, flush=True)

    if not args.apply:
        print("Dry run: no changes made", flush=True)
        return

    if os.geteuid() != 0:
        raise PermissionError("Maintenance requires root")

    # Recheck system state before performing destructive operations.
    if (
        subprocess.check_output(
            command + ["--list-generations"],
            env=env,
            text=True,
        ) != listing
        or PROFILE.resolve(strict=True) != profile_target
        or system_target(PROFILE, env) != running
        or Path("/run/current-system").resolve(strict=True) != running
        or Path("/run/booted-system").resolve(strict=True) != booted
    ):
        raise RuntimeError("System state changed; refusing maintenance")

    if candidates:
        subprocess.run(
            command
            + ["--delete-generations"]
            + list(map(str, candidates)),
            env=env,
            check=True,
        )

    # Collect unreachable paths without deleting other profiles.
    subprocess.run(
        ["nix-collect-garbage"],
        env=env,
        check=True,
    )

    subprocess.run(
        ["nix-store", "--optimise"],
        env=env,
        check=True,
    )


if __name__ == "__main__":
    main()

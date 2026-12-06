#!/usr/bin/env python3
"""Conservative cleanup of obsolete Brokkr CI images."""

import argparse
import json
import os
from pathlib import Path
import pwd
import re
import subprocess

REPOSITORY = "forgejo.fiordland-gar.ts.net/zanbee/brokkr-ci"
REFERENCE = re.compile(
    re.escape(REPOSITORY) + r"@sha256:[0-9a-f]{64}"
)
IMAGE_ID = re.compile(r"[0-9a-f]{64}")

KEEP = 3


def require(condition, message):
    if not condition:
        raise ValueError(message)


def podman(*args):
    return subprocess.check_output(
        ["podman", "--remote=false", *args],
        text=True,
    )


def image_id(value):
    result = value.removeprefix("sha256:")
    require(IMAGE_ID.fullmatch(result), "Invalid image ID")
    return result


def validate_history(history):
    require(
        isinstance(history, list) and len(history) >= KEEP,
        "Insufficient image history",
    )

    require(
        all(
            isinstance(ref, str) and REFERENCE.fullmatch(ref)
            for ref in history
        ),
        "Invalid image reference",
    )

    require(
        len(history) == len(set(history)),
        "Duplicate image reference",
    )


def eligible(image, reference):
    # Protect tagged images and images with additional aliases.
    return (
        image["RepoTags"] == []
        and image["RepoDigests"] == [reference]
        and image["Digest"] == reference.split("@", 1)[1]
    )


def plan(history, images):
    validate_history(history)

    active = history[0]

    require(
        any(active in (image.get("RepoDigests") or [])
            for image in images),
        "Active CI image missing; refusing cleanup",
    )

    candidates = []

    for image in images:
        identifier = image_id(image["Id"])

        for reference in history[KEEP:]:
            if eligible(image, reference):
                candidates.append((identifier, reference))

    return candidates


def inventory():
    identifiers = sorted({
        image_id(value)
        for value in podman(
            "images", "--quiet", "--no-trunc"
        ).splitlines()
        if value.strip()
    })

    if not identifiers:
        return []

    return json.loads(
        podman("image", "inspect", *identifiers)
    )


def containers_using(identifier):
    return podman(
        "ps", "--all", "--quiet",
        "--filter", f"ancestor={identifier}",
    ).splitlines()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", required=True, type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    require(
        pwd.getpwuid(os.geteuid()).pw_name == "forgejo-runner",
        "Must run as forgejo-runner",
    )

    require(
        podman(
            "info", "--format", "{{.Host.Security.Rootless}}"
        ).strip() == "true",
        "Rootless Podman required",
    )

    history = json.loads(args.history.read_text())
    candidates = plan(history, inventory())

    print("Protected CI image references:", flush=True)

    for reference in history[:KEEP]:
        print(f"  KEEP {reference}", flush=True)

    ready = []

    for identifier, reference in candidates:
        if containers_using(identifier):
            print(f"  KEEP {identifier[:12]}: in use", flush=True)
            continue

        print(
            f"  CANDIDATE {identifier[:12]} {reference}",
            flush=True,
        )

        ready.append((identifier, reference))

    print(f"Images eligible for deletion: {len(ready)}", flush=True)

    if not args.apply:
        print("Dry run: no changes made", flush=True)
        return

    # Avoid maintenance while CI containers are running.
    if podman("ps", "--quiet").strip():
        print("Active containers detected; skipping cleanup")
        return

    for identifier, reference in ready:
        # Revalidate metadata and container usage before removal.
        image = json.loads(
            podman("image", "inspect", identifier)
        )[0]

        if not eligible(image, reference):
            print(f"Skipping {identifier[:12]}: metadata changed")
            continue

        if containers_using(identifier):
            print(f"Skipping {identifier[:12]}: image in use")
            continue

        if podman("ps", "--quiet").strip():
            print("Active containers detected; stopping cleanup")
            return

        print(f"Removing {reference}", flush=True)

        # Never force removal or prune parent images.
        print(podman("rmi", "--no-prune", reference), flush=True)

    print("Image maintenance completed", flush=True)


if __name__ == "__main__":
    main()

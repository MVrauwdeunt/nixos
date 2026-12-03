#!/usr/bin/env python3
"""Conservative PR impact scope for reviewed, pinned-image-only updates."""

import argparse
import json
import re
import subprocess

# Review the host/module routing before changing this revision.
REVIEWED = "fe6ec186f90b00fc706582ee6cb74a0d4bd9f433"

# These modules are imported by the indicated hosts at REVIEWED.
OWNERS = {
    "bifrost": "authelia caddy",
    "mimir": "seerr prowlarr radarr sonarr bazarr lidarr sabnzbd soularr "
             "soulsync slskd lidify profilarr houndarr gluetun arr-dashboard "
             "jellyfin mediamtx",
    "saga": "actual-budget actual-mcp allos allos-mcp mazanoke pdf paperless "
            "dawarich wanderer filebrowser spoolman tasktrove karakeep mealie "
            "adventurelog immich manyfold lubelogger wallos "
            "actual-bunq-importer actual-wallos-importer",
    "sif": "beszel forgejo netalertx unifi n8n garmin-bridge homelable "
           "dependency-track homebox",
    "vili": "open-webui litellm honcho",
}

ROUTES = {}

for host, names in OWNERS.items():
    for name in names.split():
        ROUTES.setdefault(
            f"modules/containers/{name}.nix", set()
        ).add(host)

ROUTES["hosts/bifrost/default.nix"] = {"bifrost"}

# CI-only files reviewed as not part of any NixOS configuration.
CI_ONLY = {
    ".forgejo/workflows/nix-check.yml",
    "ci/run-selective-pr-scan.py",
    "ci/test-selective-pr-scan.py",
    "ci/check-impact.sh",
    "ci/plan-impact.py",
    "ci/test-plan-impact.py",
}

# Preserve the registry and repository; mask only pinned tags/digests.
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


def reviewed_changes(base, head, allow_ci=False):
    selected = set()

    for path, regular in changes(base, head):
        if allow_ci and path in CI_ONLY:
            continue

        if path not in ROUTES or not regular:
            return None, f"Unreviewed change: {path}"

        if not pin_only(
            git("show", f"{base}:{path}"),
            git("show", f"{head}:{path}"),
        ):
            return None, f"Non-pin change: {path}"

        selected.update(ROUTES[path])

    return sorted(selected), "Reviewed image pin changes"


def plan(base, head):
    try:
        # Never assume that old routing remains valid after a refactor.
        git("merge-base", "--is-ancestor", REVIEWED, base)
        git("merge-base", "--is-ancestor", base, head)

        checked, reason = reviewed_changes(
            REVIEWED, base, allow_ci=True
        )

        if checked is None:
            return {
                "hosts": None,
                "reason": f"Routing guard: {reason}",
            }

        selected, reason = reviewed_changes(base, head)

        if not selected:
            return {
                "hosts": None,
                "reason": reason if selected is None
                else "No eligible image changes",
            }

        return {
            "hosts": selected,
            "reason": reason,
        }

    except (
        OSError,
        ValueError,
        subprocess.CalledProcessError,
    ) as exc:
        return {
            "hosts": None,
            "reason": f"Scope unavailable: {exc}",
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("head")
    args = parser.parse_args()

    print(json.dumps(plan(args.base, args.head)))

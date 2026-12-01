#!/usr/bin/env python3
"""Retrieve a trusted historical security audit from Forgejo."""

import argparse
import io
import json
import re
import stat
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from audit_common import REPORTS, load_audit
from forgejo_common import (
    MAX_MEMBER,
    MAX_ZIP,
    forgejo_connection,
    pages,
    request,
    require,
)


def eligible_run(run, current_id):
    return (
        int(run["id"]) < current_id
        and run.get("workflow_id") == "security-audit.yml"
        and run.get("status") == "success"
        and run.get("prettyref") == "main"
        and run.get("trigger_event")
        in ("schedule", "workflow_dispatch")
        and run.get("is_fork_pull_request") is False
    )


def select_artifact(run, artifacts):
    matches = []

    for artifact in artifacts:
        match = re.fullmatch(
            rf"security-audit-{int(run['id'])}-([1-9][0-9]*)",
            artifact["name"],
        )

        if not match:
            continue

        if artifact.get("expired") is not False:
            continue

        require(
            int(artifact["run_id"]) == int(run["id"]),
            "Artifact run ID mismatch",
        )

        matches.append((int(match.group(1)), artifact))

    if not matches:
        return None

    attempt = max(number for number, _ in matches)

    selected = [
        artifact
        for number, artifact in matches
        if number == attempt
    ]

    require(
        len(selected) == 1,
        "Ambiguous audit artifact",
    )

    return selected[0]


def find_previous_audit(base_url, headers, current_id):
    runs = pages(
        base_url + "/actions/runs",
        headers,
        "workflow_runs",
    )

    eligible = sorted(
        (
            run for run in runs
            if eligible_run(run, current_id)
        ),
        key=lambda run: int(run["id"]),
        reverse=True,
    )

    for run in eligible:
        artifacts = pages(
            f"{base_url}/actions/runs/"
            f"{int(run['id'])}/artifacts",
            headers,
        )

        artifact = select_artifact(run, artifacts)

        if artifact is not None:
            return run, artifact

    return None


def extract_audit(raw, destination, run, artifact, current, include_sboms=False):
    destination = Path(destination)

    require(
        not destination.exists()
        and not destination.is_symlink(),
        "Baseline destination already exists",
    )

    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        members = archive.infolist()

        require(
            len(members) <= 5000,
            "Too many ZIP members",
        )

        require(
            sum(member.file_size for member in members)
            <= 2 * 1024**3,
            "ZIP exceeds expanded size limit",
        )

        files = {}

        for member in members:
            name = member.filename

            require(
                not name.startswith("/")
                and "\\" not in name
                and all(
                    part not in ("", ".", "..")
                    for part in name.rstrip("/").split("/")
                ),
                "Unsafe ZIP path",
            )

            require(
                not stat.S_ISLNK(member.external_attr >> 16),
                "ZIP symlink rejected",
            )

            if member.is_dir():
                continue

            require(
                name not in files
                and member.file_size <= MAX_MEMBER,
                "Invalid ZIP member",
            )

            files[name] = member

        def read(name):
            require(
                name in files,
                f"Missing artifact member: {name}",
            )
            return archive.read(files[name])

        meta = json.loads(read("metadata.json"))

        require(
            str(meta["run_id"]) == str(run["id"]),
            "Audit run ID mismatch",
        )

        require(
            meta["revision"] == run["commit_sha"],
            "Audit revision mismatch",
        )

        require(
            artifact["name"]
            == f"security-audit-{run['id']}-{meta['run_attempt']}",
            "Artifact name mismatch",
        )

        require(
            datetime.fromisoformat(meta["finished_at"])
            <= datetime.fromisoformat(current["started_at"]),
            "Baseline overlaps candidate audit",
        )

        require(
            meta["platform"] == current["platform"],
            "Platform mismatch",
        )

        images = read("images.txt").decode().splitlines()

        require(
            images
            and all(images)
            and len(images) == len(set(images)),
            "Invalid inventory",
        )

        expected = {
            "metadata.json",
            "images.txt",
            "reports/summary.md",
            "sbom/summary.md",
        }

        for image in images:
            image_hash = REPORTS.image_id(image)

            expected.add(
                f"reports/{image_hash}.json"
            )

            expected.add(
                f"sbom/{image_hash}.cdx.json"
            )

        require(
            set(files) == expected,
            "Unexpected or missing audit files",
        )

        # Preserve SBOMs only when requested.
        destination.parent.mkdir(
            parents=True, exist_ok=True
        )

        with tempfile.TemporaryDirectory(
            dir=destination.parent,
            prefix=".baseline-",
        ) as temporary:

            staged = Path(temporary) / "audit"
            staged.mkdir()

            for name in sorted(expected):
                if name.startswith("sbom/") and not include_sboms:
                    continue

                target = staged / name

                target.parent.mkdir(
                    parents=True, exist_ok=True
                )

                target.write_bytes(read(name))

            # Validate reports before publishing the baseline.
            load_audit(staged)

            staged.rename(destination)


def fetch_previous_audit(candidate, destination):
    candidate = Path(candidate)

    current, _ = load_audit(candidate)
    return fetch_for_context(current, destination)


def fetch_for_context(current, destination, include_sboms=False):
    current_id = int(current["run_id"])

    base_url, headers = forgejo_connection()

    selected = find_previous_audit(
        base_url,
        headers,
        current_id,
    )

    if selected is None:
        print("No eligible historical audit available")
        return 3

    run, artifact = selected

    require(
        0 < artifact["size_in_bytes"] <= MAX_ZIP,
        "Artifact size outside limits",
    )

    artifact_id = int(artifact["id"])

    print(
        f"Selected audit {run['id']}, "
        f"artifact {artifact_id}",
        flush=True,
    )

    raw = request(
        f"{base_url}/actions/artifacts/{artifact_id}/zip",
        headers,
        limit=MAX_ZIP,
    )

    extract_audit(
        raw,
        destination,
        run,
        artifact,
        current,
        include_sboms=include_sboms,
    )

    print(f"Validated baseline: {destination}")

    return 0


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    parser.add_argument("candidate", type=Path)
    parser.add_argument("destination", type=Path)

    parser.add_argument("--before-scan", action="store_true")
    args = parser.parse_args()

    if args.before_scan:
        current = json.loads(args.candidate.read_text())
        return fetch_for_context(
            current, args.destination, include_sboms=True
        )

    return fetch_previous_audit(
        args.candidate,
        args.destination,
    )


if __name__ == "__main__":
    raise SystemExit(main())

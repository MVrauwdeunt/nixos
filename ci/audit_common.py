"""Load complete historical audits and resolve immutable image identities."""

import importlib.util
import json
import re
from pathlib import Path


def load_module(filename):
    spec = importlib.util.spec_from_file_location(
        filename.replace("-", "_"),
        Path(__file__).with_name(filename),
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


REPORTS = load_module("compare-image-reports.py")
ENGINE = REPORTS.ENGINE
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def repository(reference):
    name = ENGINE.repository_name(reference)
    first = name.split("/")[0]

    if "/" not in name or not (
        "." in first or ":" in first or first == "localhost"
    ):
        name = "docker.io/" + name

    if name.startswith("index.docker.io/"):
        name = "docker.io/" + name.split("/", 1)[1]

    if name.startswith("docker.io/") and name.count("/") == 1:
        name = "docker.io/library/" + name.split("/", 1)[1]

    return name


def identity(reference, report):
    name = repository(reference)
    metadata = report.get("Metadata", {})
    digests = metadata.get("RepoDigests") or []

    require(isinstance(digests, list), "Invalid RepoDigests")

    matches = set()

    for value in digests:
        if isinstance(value, str):
            ref, sep, digest = value.partition("@")

            if (
                sep
                and repository(ref) == name
                and DIGEST.fullmatch(digest)
            ):
                matches.add(digest)

    _, sep, pinned = reference.partition("@")

    if sep:
        require(
            DIGEST.fullmatch(pinned),
            f"Invalid pinned digest: {reference}",
        )

        # A pinned index digest may differ from a platform manifest digest.
        return name, pinned

    require(
        len(matches) == 1,
        f"No unambiguous digest: {reference}",
    )

    return name, next(iter(matches))


def load_audit(path):
    path = Path(path)

    metadata = json.loads(
        (path / "metadata.json").read_text()
    )

    require(
        metadata.get("branch") == "main",
        "Expected main audit",
    )

    require(
        metadata.get("platform") == "linux/amd64",
        "Unexpected platform",
    )

    require(
        metadata.get("scan_exit_code") == 0
        and metadata.get("sbom_exit_code") == 0,
        "Incomplete audit",
    )

    images = [
        line.strip()
        for line in (path / "images.txt").read_text().splitlines()
        if line.strip()
    ]

    require(
        len(images) == len(set(images)),
        "Duplicate inventory reference",
    )

    require(
        len(images) > 0
        and all(
            metadata.get(key) == len(images)
            for key in (
                "images_selected",
                "reports_generated",
                "sboms_generated",
            )
        ),
        "Audit count mismatch",
    )

    expected = {
        REPORTS.image_id(image) + ".json"
        for image in images
    }

    actual = {
        file.name
        for file in (path / "reports").glob("*.json")
    }

    require(
        expected == actual,
        "Report inventory mismatch",
    )

    groups = {}

    for image in sorted(images):
        report = REPORTS.load_image_report(
            path / "reports", image
        )

        key = identity(image, report)
        findings = ENGINE.extract_findings(report)[0]

        if key in groups:
            group = groups[key]

            require(
                group["findings"] == findings,
                f"Conflicting alias findings: {key}",
            )

            group["references"].append(image)

        else:
            # Canonicalize only the artifact name, not vulnerability data.
            report = dict(
                report,
                ArtifactName="@".join(key),
            )

            groups[key] = {
                "references": [image],
                "report": report,
                "findings": findings,
            }

    return metadata, groups

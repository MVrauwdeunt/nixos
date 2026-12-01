"""Shared access to existing Forgejo API helpers."""

import importlib.util
import os
from pathlib import Path


def load_importer():
    path = (
        Path(__file__).resolve().parents[1]
        / "modules/services/sbom-importer.py"
    )

    spec = importlib.util.spec_from_file_location(
        "sbom_importer", path
    )

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    return module


IMPORTER = load_importer()

request = IMPORTER.request
pages = IMPORTER.pages
require = IMPORTER.require

MAX_ZIP = IMPORTER.MAX_ZIP
MAX_MEMBER = IMPORTER.MAX_MEMBER


def forgejo_connection():
    server = os.environ["GITHUB_SERVER_URL"].rstrip("/")
    repository = os.environ["GITHUB_REPOSITORY"]
    token = os.environ["FORGEJO_TOKEN"].strip()

    require(
        server.startswith("https://"),
        "Expected HTTPS Forgejo server",
    )

    require(
        bool(token) and "\n" not in token,
        "Invalid Forgejo token",
    )

    return (
        f"{server}/api/v1/repos/{repository}",
        {"Authorization": f"token {token}"},
    )

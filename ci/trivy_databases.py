#!/usr/bin/env python3
"""Prepare private Trivy databases from a trusted read-only snapshot."""

import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

SOURCE = Path("/trivy-ci-cache")

FILES = (
    "db/trivy.db",
    "db/metadata.json",
    "java-db/trivy-java.db",
    "java-db/metadata.json",
    "trivy-version",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def command(args):
    env = os.environ.copy()

    for key in ("GITHUB_TOKEN", "FORGEJO_TOKEN"):
        env.pop(key, None)

    subprocess.run(args, env=env, check=True)


def timestamp(value):
    result = datetime.fromisoformat(value)
    require(result.tzinfo is not None, "Missing timestamp timezone")
    return result


DATABASES = (
    ("db", 2, "trivy.db", "--download-db-only", "--vuln-db"),
    ("java-db", 1, "trivy-java.db", "--download-java-db-only", "--java-db"),
)


def validate_database(directory, name, schema, filename):
    now = datetime.now(timezone.utc)
    data = json.loads((directory / name / "metadata.json").read_text())
    require(data["Version"] == schema, f"Wrong schema: {name}")

    updated = timestamp(data["UpdatedAt"])
    expires = timestamp(data["NextUpdate"])

    require(updated <= now < expires, f"Expired or future database: {name}")
    require(
        (now - updated).total_seconds() <= (86400 if schema == 2 else 259200),
        f"Database too old: {name}",
    )
    require((directory / name / filename).stat().st_size > 0,
            f"Empty database: {name}")


def validate_metadata(directory):
    for name, schema, filename, _, _ in DATABASES:
        validate_database(directory, name, schema, filename)


def manifest(directory):
    lines = []

    for name in FILES:
        with (directory / name).open("rb") as handle:
            digest = hashlib.file_digest(
                handle, "sha256"
            ).hexdigest()

        lines.append(f"{digest}  {name}\n")

    return "".join(lines)


def seed(cache, source, version):
    # Never overwrite databases already present in the job-local cache.
    if any(
        (cache / name).exists() or (cache / name).is_symlink()
        for name in ("db", "java-db")
    ):
        return False

    with tempfile.TemporaryDirectory(
        dir=cache, prefix=".seed-"
    ) as temporary:

        stage = Path(temporary)

        try:
            with (source / "snapshot.lock").open("rb") as lock:
                fcntl.flock(
                    lock, fcntl.LOCK_SH | fcntl.LOCK_NB
                )

                current = (source / "current").resolve(strict=True)

                require(
                    current.parent == source.resolve()
                    and current.name.startswith("snapshot."),
                    "Invalid snapshot location",
                )

                require(
                    (current / "trivy-version").read_text().strip()
                    == version,
                    "Scanner version mismatch",
                )

                validate_metadata(current)

                for name in FILES + ("SHA256SUMS",):
                    src = current / name

                    require(
                        src.is_file()
                        and not src.is_symlink()
                        and src.resolve().is_relative_to(current),
                        f"Unsafe snapshot file: {name}",
                    )

                    dest = stage / name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(src, dest)

            # Validate the private copy after releasing the reader lock.
            require(
                manifest(stage)
                == (stage / "SHA256SUMS").read_text(),
                "Snapshot checksum mismatch",
            )

            validate_metadata(stage)

        except (OSError, ValueError, TypeError, KeyError) as exc:
            print(
                f"Trivy snapshot unavailable: {exc}; "
                "using normal database preparation",
                flush=True,
            )
            return False

        # Publication failures must fail the job, not leave a mixed snapshot.
        for name in ("db", "java-db"):
            (stage / name).rename(cache / name)

        print(
            "Trivy database source: trusted snapshot",
            flush=True,
        )

        return True


def prepare_databases(cache, source=SOURCE):
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)

    version = subprocess.check_output(
        ["trivy", "--version"],
        text=True,
    ).splitlines()[0]

    if seed(cache, Path(source), version):
        return

    print(
        "Trivy database source: normal preparation",
        flush=True,
    )

    for name, schema, filename, option, clean in DATABASES:
        require(not (cache / name).is_symlink(), f"Unsafe local database: {name}")
        if (cache / name).exists():
            try:
                validate_database(cache, name, schema, filename)
            except (OSError, ValueError, TypeError, KeyError) as exc:
                print(f"Refreshing invalid local database {name}: {exc}",
                      flush=True)
                command(["trivy", "clean", "--cache-dir", str(cache), clean])

        command([
            "trivy", "image",
            "--cache-dir", str(cache),
            "--timeout", "15m",
            "--skip-version-check", "--no-progress", option,
        ])

    validate_metadata(cache)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", required=True, type=Path)
    args = parser.parse_args()
    prepare_databases(args.cache_dir)

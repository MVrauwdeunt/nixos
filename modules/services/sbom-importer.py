
#!/usr/bin/env python3
"""Import trusted Forgejo audit artifacts into Dependency-Track."""

import hashlib
import io
import json
import os
import re
import sqlite3
import stat
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from pathlib import Path


FORGEJO = (
    "https://forgejo.fiordland-gar.ts.net"
    "/api/v1/repos/zanbee/nixos"
)

DTRACK = "http://127.0.0.1:20282/api/v1"

MAX_ZIP = 512 * 1024**2
MAX_MEMBER = 64 * 1024**2

DIGEST = re.compile(r"sha256:[0-9a-f]{64}")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("Unexpected HTTP redirect")


OPENER = urllib.request.build_opener(NoRedirect())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def credential(name):
    value = (
        Path(os.environ["CREDENTIALS_DIRECTORY"]) / name
    ).read_text().strip()

    require(
        bool(value) and "\n" not in value,
        "Invalid credential",
    )

    return value


def request(url, headers, data=None, limit=MAX_MEMBER):
    req = urllib.request.Request(
        url,
        data=data,
        headers=headers,
    )

    with OPENER.open(req, timeout=120) as response:
        result = response.read(limit + 1)

    require(
        len(result) <= limit,
        "HTTP response exceeds size limit",
    )

    return result


def api(url, headers):
    return json.loads(request(url, headers))


def pages(url, headers, key=None):
    for page in range(1, 1001):
        query = urllib.parse.urlencode({
            "page": page,
            "limit": 50,
        })

        result = api(f"{url}?{query}", headers)
        items = result[key] if key else result

        require(
            isinstance(items, list),
            "Unexpected list response",
        )

        if not items:
            return

        yield from items

    raise ValueError("Pagination safety limit reached")


class ArtifactIdentityError(ValueError):
    """An artifact contains an unverifiable image identity."""


def project_identity(image, report):
    ref, sep, pinned = image.partition("@")

    name = (
        ref.rsplit(":", 1)[0]
        if ":" in ref.rsplit("/", 1)[-1]
        else ref
    )

    repo_digests = (
        report.get("Metadata", {}).get("RepoDigests")
        or []
    )

    matches = {
        value.split("@", 1)[1]
        for value in repo_digests
        if isinstance(value, str)
        and value.startswith(name + "@")
        and DIGEST.fullmatch(value.split("@", 1)[1])
    }

    if sep:
        require(
            DIGEST.fullmatch(pinned),
            "Invalid pinned digest",
        )

        # Preserve the immutable registry reference rather
        # than substituting a platform-specific image ID.
        return name, pinned

    if len(matches) != 1:
        raise ArtifactIdentityError(
            f"No unambiguous repository digest for {image}"
        )

    return name, matches.pop()


def validate_archive(raw, run, artifact):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        members = archive.infolist()

        require(
            len(members) <= 5000,
            "Too many ZIP members",
        )

        require(
            sum(m.file_size for m in members)
            <= 2 * 1024**3,
            "ZIP exceeds expanded size limit",
        )

        files = {}

        # Validate archive entries without extracting files.
        for member in members:
            name = member.filename

            require(
                not name.startswith("/")
                and "\\" not in name
                and all(
                    p not in ("", ".", "..")
                    for p in name.rstrip("/").split("/")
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

        images = (
            read("images.txt")
            .decode()
            .splitlines()
        )

        require(
            images
            and len(set(images)) == len(images)
            and all(images),
            "Invalid inventory",
        )

        require(
            meta["branch"] == "main"
            and meta["platform"] == "linux/amd64",
            "Unexpected audit target",
        )

        require(
            meta["revision"] == run["commit_sha"],
            "Audit revision differs from workflow revision",
        )

        require(
            str(meta["run_id"]) == str(run["id"]),
            "Run ID mismatch",
        )

        attempt = str(meta["run_attempt"])

        require(
            attempt.isdigit() and int(attempt) > 0,
            "Invalid attempt",
        )

        require(
            artifact["name"]
            == f"security-audit-{run['id']}-{attempt}",
            "Artifact name mismatch",
        )

        require(
            meta["scan_exit_code"]
            == meta["sbom_exit_code"]
            == 0,
            "Audit incomplete",
        )

        require(
            meta["images_selected"]
            == meta["reports_generated"]
            == meta["sboms_generated"]
            == len(images),
            "Audit count mismatch",
        )

        expected = {
            "images.txt",
            "metadata.json",
            "reports/summary.md",
            "sbom/summary.md",
        }

        uploads = []

        # Match each inventory entry to its report and SBOM.
        for image in images:
            image_hash = hashlib.sha256(
                image.encode()
            ).hexdigest()

            report_path = f"reports/{image_hash}.json"
            bom_path = f"sbom/{image_hash}.cdx.json"

            expected.update((report_path, bom_path))

            report = json.loads(read(report_path))

            bom_bytes = read(bom_path)
            bom = json.loads(bom_bytes)

            require(
                report["ArtifactName"] == image,
                "Report image mismatch",
            )

            require(
                bom["bomFormat"] == "CycloneDX"
                and isinstance(bom["specVersion"], str),
                "Invalid BOM format",
            )

            require(
                bom["metadata"]["component"]["name"] == image,
                "BOM image mismatch",
            )

            require(
                isinstance(bom.get("components", []), list),
                "Invalid BOM components",
            )

            name, version = project_identity(image, report)

            uploads.append((
                image_hash,
                name,
                version,
                bom_bytes,
            ))

        require(
            set(files) == expected,
            "Unexpected or missing artifact files",
        )

        return uploads


class BOMSchemaError(ValueError):
    """Dependency-Track explicitly rejected a BOM schema."""


def is_bom_schema_error(status, detail):
    if status != 400:
        return False

    try:
        body = json.loads(detail)
    except ValueError:
        return False

    return (
        isinstance(body, dict)
        and body.get("status") == 400
        and body.get("title") == "The uploaded BOM is invalid"
        and body.get("detail") == "Schema validation failed"
    )


def upload(headers, name, version, bom):
    boundary = uuid.uuid4().hex
    parts = []

    fields = [
        ("projectName", name),
        ("projectVersion", version),
        ("autoCreate", "true"),
    ]

    # Construct multipart form data using the standard library.
    for field, value in fields:
        parts.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{field}"\r\n'
                f"\r\n{value}\r\n"
            ).encode()
        )

    parts.append(
        (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; '
            'name="bom"; filename="bom.json"\r\n'
            "Content-Type: application/json\r\n\r\n"
        ).encode()
        + bom
        + b"\r\n"
    )

    parts.append(
        f"--{boundary}--\r\n".encode()
    )

    try:
        result = json.loads(
            request(
                DTRACK + "/bom",
                {
                    **headers,
                    "Content-Type": (
                        f"multipart/form-data; boundary={boundary}"
                    ),
                },
                b"".join(parts),
            )
        )

    except urllib.error.HTTPError as exc:
        # Capture bounded API diagnostics without logging
        # request headers or known credential values.
        try:
            with exc:
                detail = exc.read(4096).decode(
                    "utf-8",
                    errors="replace",
                )
        except (OSError, ValueError):
            detail = "Unable to read API response body"

        schema_error = is_bom_schema_error(exc.code, detail)

        for value in headers.values():
            if isinstance(value, str) and value:
                detail = detail.replace(
                    value,
                    "[REDACTED]",
                )

        # Remove control characters and keep the error
        # on a single journal entry.
        detail = "".join(
            char if char.isprintable() else " "
            for char in detail
        )

        detail = " ".join(detail.split())

        print(
            f"BOM upload failed for {name}@{version}: "
            f"HTTP {exc.code}: "
            f"{detail or 'No response body'}",
            file=sys.stderr,
            flush=True,
        )

        if schema_error:
            raise BOMSchemaError(
                "Dependency-Track BOM schema validation failed"
            ) from exc

        raise

    return (
        str(uuid.UUID(result["projectUuid"])),
        str(uuid.UUID(result["token"])),
    )


def poll(db, headers):
    pending = db.execute(
        """
        SELECT artifact_id, image_hash, token
        FROM uploads
        WHERE status = 'accepted'
        """
    ).fetchall()

    for artifact_id, image_hash, token in pending:
        result = api(
            f"{DTRACK}/event/token/{token}",
            headers,
        )

        processing = result["processing"]

        require(
            type(processing) is bool,
            "Unexpected processing response",
        )

        if not processing:
            # An idle token does not prove successful processing.
            db.execute(
                """
                UPDATE uploads
                SET status = 'idle'
                WHERE artifact_id = ?
                AND image_hash = ?
                """,
                (artifact_id, image_hash),
            )

            db.commit()

            print(
                f"Artifact {artifact_id}: "
                f"{image_hash} no longer processing",
                flush=True,
            )


def main():
    dry_run = "--dry-run" in sys.argv[1:]

    forgejo = {
        "Authorization": (
            "token " + credential("forgejo-token")
        )
    }

    dtrack = {
        "X-Api-Key": credential(
            "dependency-track-api-key"
        )
    }

    state = Path(
        os.environ.get(
            "STATE_DIRECTORY",
            "/var/lib/sbom-importer",
        )
    )

    # Dry runs must not modify persistent state.
    db = sqlite3.connect(
        ":memory:"
        if dry_run
        else state / "state.sqlite3"
    )

    db.execute(
        """
        CREATE TABLE IF NOT EXISTS uploads (
            artifact_id INTEGER,
            image_hash TEXT,
            project_uuid TEXT,
            token TEXT,
            status TEXT,
            PRIMARY KEY (artifact_id, image_hash)
        )
        """
    )

    db.execute(
        """
        CREATE TABLE IF NOT EXISTS artifacts (
            id INTEGER PRIMARY KEY
        )
        """
    )

    db.execute(
        """
        CREATE TABLE IF NOT EXISTS rejected_artifacts (
            id INTEGER PRIMARY KEY,
            reason TEXT NOT NULL,
            rejected_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    db.commit()

    db.execute("""
        CREATE TABLE IF NOT EXISTS rejected_boms (
            artifact_id INTEGER NOT NULL,
            image_hash TEXT NOT NULL,
            reason TEXT NOT NULL,
            rejected_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (artifact_id, image_hash)
        )
    """)

    db.commit()

    # Check previously accepted asynchronous uploads.
    if not dry_run:
        poll(db, dtrack)

    runs = list(
        pages(
            FORGEJO + "/actions/runs",
            forgejo,
            "workflow_runs",
        )
    )

    # Process older audits before newer audits.
    for run in sorted(runs, key=lambda r: r["id"]):

        # Only accept successful audits from trusted main runs.
        if not (
            run.get("workflow_id") == "security-audit.yml"
            and run.get("status") == "success"
            and run.get("prettyref") == "main"
            and run.get("trigger_event")
            in ("schedule", "workflow_dispatch")
            and run.get("is_fork_pull_request") is False
        ):
            continue

        artifacts_url = (
            f"{FORGEJO}/actions/runs/"
            f"{int(run['id'])}/artifacts"
        )

        for artifact in pages(artifacts_url, forgejo):
            aid = int(artifact["id"])

            if (
                artifact.get("expired") is not False
                or not artifact["name"].startswith(
                    f"security-audit-{run['id']}-"
                )
            ):
                continue

            require(
                artifact["run_id"] == run["id"],
                "Artifact belongs to another run",
            )

            # Skip artifacts whose BOMs have all been accounted for.
            if db.execute(
                "SELECT 1 FROM artifacts WHERE id = ?",
                (aid,),
            ).fetchone():
                continue

            rejected = db.execute(
                "SELECT reason FROM rejected_artifacts WHERE id = ?",
                (aid,),
            ).fetchone()

            if rejected:
                print(
                    f"Artifact {aid}: previously rejected: {rejected[0]}",
                    flush=True,
                )
                continue

            require(
                0 < artifact["size_in_bytes"] <= MAX_ZIP,
                "Artifact size outside limits",
            )

            raw = request(
                f"{FORGEJO}/actions/artifacts/{aid}/zip",
                forgejo,
                limit=MAX_ZIP,
            )

            try:
                uploads = validate_archive(
                    raw,
                    run,
                    artifact,
                )

            except ArtifactIdentityError as exc:
                print(
                    f"Artifact {aid}: rejected: {exc}",
                    file=sys.stderr,
                    flush=True,
                )

                if not dry_run:
                    db.execute(
                        """
                        INSERT INTO rejected_artifacts (id, reason)
                        VALUES (?, ?)
                        """,
                        (aid, str(exc)),
                    )

                    db.commit()

                continue

            print(
                f"Artifact {aid}: "
                f"validated {len(uploads)} SBOMs",
                flush=True,
            )

            for image_hash, name, version, bom in uploads:
                if dry_run:
                    print(
                        f"Would upload {name}@{version}",
                        flush=True,
                    )
                    continue

                # Resume interrupted artifacts without
                # repeating previously accepted uploads.
                if db.execute(
                    """
                    SELECT 1 FROM uploads
                    WHERE artifact_id = ?
                    AND image_hash = ?
                    """,
                    (aid, image_hash),
                ).fetchone():
                    continue

                if db.execute(
                    """
                    SELECT 1 FROM rejected_boms
                    WHERE artifact_id = ?
                    AND image_hash = ?
                    """,
                    (aid, image_hash),
                ).fetchone():
                    continue

                try:
                    project, token = upload(
                        dtrack,
                        name,
                        version,
                        bom,
                    )

                except BOMSchemaError as exc:
                    db.execute(
                        """
                        INSERT INTO rejected_boms
                        (artifact_id, image_hash, reason)
                        VALUES (?, ?, ?)
                        """,
                        (aid, image_hash, str(exc)),
                    )

                    db.commit()

                    print(
                        f"Artifact {aid}: rejected BOM "
                        f"{name}@{version}: {exc}",
                        file=sys.stderr,
                        flush=True,
                    )

                    continue

                db.execute(
                    """
                    INSERT INTO uploads
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        aid,
                        image_hash,
                        project,
                        token,
                        "accepted",
                    ),
                )

                db.commit()

                print(
                    f"Accepted {name}@{version}, "
                    f"project {project}",
                    flush=True,
                )

            if not dry_run:
                rejected_count = db.execute(
                    """
                    SELECT COUNT(*) FROM rejected_boms
                    WHERE artifact_id = ?
                    """,
                    (aid,),
                ).fetchone()[0]

                if rejected_count:
                    print(
                        f"Artifact {aid}: completed with "
                        f"{rejected_count} rejected BOM(s)",
                        file=sys.stderr,
                        flush=True,
                    )

                db.execute(
                    "INSERT INTO artifacts VALUES (?)",
                    (aid,),
                )

                db.commit()

    if not dry_run:
        poll(db, dtrack)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(
            f"Import failed: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )

        sys.exit(1)

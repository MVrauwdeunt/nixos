import copy
import json
import os
import secrets
import subprocess
import tempfile
import time
from pathlib import Path

import vdf


HOME = Path.home()
STEAM = HOME / ".local/share/Steam"
MOUNT = Path("/mnt/games")

LIBRARIES = [
    Path(path)
    for path in json.loads(
        os.environ.get("VIDAR_STEAM_LIBRARIES", "[]")
    )
]

LABELS = json.loads(
    os.environ.get("VIDAR_STEAM_LIBRARY_LABELS", "{}")
)

FILES = [
    STEAM / "steamapps/libraryfolders.vdf",
    STEAM / "config/libraryfolders.vdf",
]


def log(message):
    print(message, flush=True)


def steam_running():
    uid = os.getuid()

    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue

        try:
            if proc.stat().st_uid != uid:
                continue

            name = (proc / "comm").read_text().strip()

            if name.startswith("steam"):
                return True

        except (OSError, PermissionError):
            continue

    return False


def library_present(folders, path):
    return any(
        isinstance(entry, dict)
        and Path(entry.get("path", "")) == path
        for entry in folders.values()
    )


def mount_available():
    try:
        # Trigger the systemd automount.
        with os.scandir(MOUNT) as entries:
            next(entries, None)

        result = subprocess.run(
            [
                "findmnt",
                "-rn",
                "-t", "nfs,nfs4",
                "-M", str(MOUNT),
                "-o", "SOURCE",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )

        return result.returncode == 0 and bool(
            result.stdout.strip()
        )

    except (OSError, subprocess.TimeoutExpired):
        return False


def atomic_write(path, data, original):
    backup = path.with_name(
        f"{path.name}.vidar-{time.time_ns()}.bak"
    )

    backup.write_bytes(original)
    backup.chmod(0o600)

    fd, temporary = tempfile.mkstemp(
        prefix=".vidar-library-",
        dir=path.parent,
    )

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            vdf.dump(data, handle, pretty=True)
            handle.flush()
            os.fsync(handle.fileno())

        os.chmod(temporary, path.stat().st_mode & 0o777)
        os.replace(temporary, path)

    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

    log(f"Updated {path}")
    log(f"Backup: {backup}")


def main():
    if not LIBRARIES:
        return

    if steam_running():
        log("Steam is running; synchronization deferred")
        return

    documents = {}

    for path in FILES:
        if not path.is_file():
            continue

        path = path.resolve()

        if path in documents:
            continue

        original = path.read_bytes()
        data = vdf.loads(original.decode("utf-8-sig"))
        folders = data.get("libraryfolders")

        if not isinstance(folders, dict):
            raise RuntimeError(f"Unexpected VDF format: {path}")

        documents[path] = {
            "original": original,
            "data": data,
            "folders": folders,
            "changed": False,
        }

    if not documents:
        log("Steam has not initialized its libraries yet")
        return

    missing = [
        library
        for library in LIBRARIES
        if not all(
            library_present(doc["folders"], library)
            for doc in documents.values()
        )
    ]

    for doc in documents.values():
        for entry in doc["folders"].values():
            if not isinstance(entry, dict):
                continue

            path = entry.get("path")
            label = LABELS.get(path)

            if label is not None and entry.get("label") != label:
                entry["label"] = label
                doc["changed"] = True
                log(f"Setting library label: {path} -> {label}")

    if not missing and not any(
        doc["changed"] for doc in documents.values()
    ):
        log("All configured Steam libraries are registered")
        return

    if missing and not mount_available():
        log("TrueNAS storage unavailable; deferred")
        return

    for library in missing:
        if not library.is_relative_to(MOUNT):
            raise RuntimeError(f"Invalid library path: {library}")

        library.mkdir(parents=True, exist_ok=True)
        (library / "steamapps").mkdir(exist_ok=True)

        if not os.access(library, os.W_OK | os.X_OK):
            raise PermissionError(f"Library not writable: {library}")

        used_indexes = set()
        existing = None

        for doc in documents.values():
            for key, entry in doc["folders"].items():
                if key.isdigit():
                    used_indexes.add(int(key))

                if (
                    isinstance(entry, dict)
                    and Path(entry.get("path", "")) == library
                ):
                    existing = (key, entry)

        if existing:
            index, entry = existing
        else:
            index = str(max(used_indexes, default=-1) + 1)

            entry = {
                "path": str(library),
                "label": LABELS.get(str(library), ""),
                "contentid": str(secrets.randbelow(2**63 - 1) + 1),
                "totalsize": "0",
                "update_clean_bytes_tally": "0",
                "time_last_update_verified": "0",
                "apps": {},
            }

        for doc in documents.values():
            folders = doc["folders"]

            if library_present(folders, library):
                continue

            if index in folders:
                raise RuntimeError(
                    f"Library index collision: {index}"
                )

            folders[index] = copy.deepcopy(entry)
            doc["changed"] = True

    if steam_running():
        log("Steam started during synchronization; deferred")
        return

    # Refuse to overwrite files modified since they were read.
    for path, doc in documents.items():
        if path.read_bytes() != doc["original"]:
            log(f"Steam configuration changed: {path}; deferred")
            return

    for path, doc in documents.items():
        if not doc["changed"]:
            continue

        if steam_running():
            log("Steam started; remaining changes deferred")
            return

        if path.read_bytes() != doc["original"]:
            log(f"Configuration changed: {path}; deferred")
            return

        atomic_write(path, doc["data"], doc["original"])

    log("Steam library synchronization completed")


if __name__ == "__main__":
    main()

import hashlib
import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time

import vdf
from PIL import Image, ImageOps
import io

BASE = pathlib.Path(sys.argv[1])
OUTPUT = pathlib.Path(sys.argv[2])
HOT_RELOAD = sys.argv[3] == "hot"

STEAM = pathlib.Path.home() / ".local/share/Steam"
CACHE = OUTPUT.parent / "vidar-game-inventory.json"

RUNTIME = pathlib.Path(os.environ["XDG_RUNTIME_DIR"])
LOADED = RUNTIME / "vidar-game-applications.digest"

LIBRARIES = [
    STEAM,
    pathlib.Path("/mnt/games/steam"),
]

EXCLUDE_IDS = {
    "228980",
    "1070560",
    "1391110",
    "1493710",
    "1628350",
    "4183110",
}

EXCLUDE_PREFIXES = (
    "proton",
    "steam linux runtime",
    "steamworks common redistributables",
)


def log(message):
    print(message, flush=True)


def read_json(path):
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)

    fd, temporary = tempfile.mkstemp(
        prefix=f".{path.name}.",
        dir=path.parent,
    )

    try:
        with os.fdopen(fd, "w") as file:
            file.write(content)

        os.replace(temporary, path)

    finally:
        pathlib.Path(temporary).unlink(missing_ok=True)


def nas_available():
    try:
        with socket.create_connection(
            ("192.168.100.200", 2049),
            timeout=2,
        ):
            return True

    except OSError:
        return False


def artwork(appid):
    cache = STEAM / "appcache/librarycache"
    cover_dir = OUTPUT.parent / "vidar-covers"

    candidates = list(cache.glob(f"{appid}_*"))

    app_dir = cache / appid

    if app_dir.is_dir():
        candidates.extend(app_dir.rglob("*"))

    def priority(path):
        name = path.name.removeprefix(
            f"{appid}_"
        ).casefold()

        if name.startswith("library_600x900"):
            return 0
        if name.startswith("library_capsule"):
            return 1
        if name.startswith("library_header"):
            return 2
        if name.startswith("header"):
            return 3

        return 99

    candidates = sorted(
        candidates,
        key=lambda path: (priority(path), str(path)),
    )

    for candidate in candidates:
        if priority(candidate) == 99:
            continue

        if candidate.suffix.lower() not in (
            ".jpg", ".jpeg", ".png", ".webp"
        ):
            continue

        if not candidate.is_file():
            continue

        temporary = None

        try:
            content = candidate.read_bytes()

            digest = hashlib.sha256(
                content
            ).hexdigest()[:16]

            target = cover_dir / f"{appid}-{digest}.png"

            if target.is_file():
                return str(target)

            cover_dir.mkdir(parents=True, exist_ok=True)

            with Image.open(io.BytesIO(content)) as source_image:
                image = ImageOps.exif_transpose(
                    source_image
                ).convert("RGB")

                image.thumbnail(
                    (600, 900),
                    Image.Resampling.LANCZOS,
                )

                fd, temporary = tempfile.mkstemp(
                    suffix=".png",
                    dir=cover_dir,
                )

                os.close(fd)

                image.save(
                    temporary,
                    format="PNG",
                    optimize=True,
                )

                os.replace(temporary, target)

            log(f"Generated cover for Steam app {appid}")

            return str(target)

        except (OSError, ValueError, Image.DecompressionBombError) as error:
            log(f"Cover conversion failed for {appid}: {error}")

        finally:
            if temporary:
                pathlib.Path(temporary).unlink(missing_ok=True)

    return "steam.png"


def scan_library(library):
    remote = library != STEAM

    if remote and not nas_available():
        raise OSError("Hoenir is unavailable")

    steamapps = library / "steamapps"
    manifests = list(steamapps.iterdir())

    if remote:
        result = subprocess.run(
            [
                "findmnt", "-rn",
                "-T", str(steamapps),
                "-o", "FSTYPE",
            ],
            capture_output=True,
            text=True,
            check=True,
        )

        if not {"nfs", "nfs4"}.intersection(result.stdout.split()):
            raise OSError("Hoenir is not mounted")

    games = {}

    for manifest in manifests:

        if not (
            manifest.name.startswith("appmanifest_")
            and manifest.suffix == ".acf"
        ):
            continue

        with manifest.open(
            encoding="utf-8-sig",
            errors="strict",
        ) as file:
            app = vdf.load(file)["AppState"]

        appid = str(app.get("appid", ""))
        name = app.get("name", "").strip()
        install_dir = app.get("installdir", "")
        flags = int(app.get("StateFlags", "0"))

        if not appid.isascii() or not appid.isdigit():
            continue

        if not name or appid in EXCLUDE_IDS:
            continue

        if name.lower().startswith(EXCLUDE_PREFIXES):
            continue

        if not flags & 4:
            continue

        if (
            not install_dir
            or install_dir in (".", "..")
            or pathlib.Path(install_dir).name != install_dir
        ):
            continue

        if not (steamapps / "common" / install_dir).is_dir():
            continue

        games[appid] = {
            "appid": appid,
            "name": name,
        }

    return games


def generate(inventory):
    config = json.loads(BASE.read_text())
    games = {}

    for library in reversed(LIBRARIES):
        games.update(inventory.get(str(library), {}))

    for appid, game in sorted(
        games.items(),
        key=lambda item: (
            item[1]["name"].casefold(),
            item[0],
        ),
    ):
        config["apps"].append({
            "name": game["name"],
            "cmd": (
                "/run/current-system/sw/bin/vidar-application "
                f"game {appid}"
            ),
            "auto-detach": False,
            "wait-all": False,
            "image-path": artwork(appid),
        })

    content = json.dumps(config, indent=2) + "\n"
    digest = hashlib.sha256(content.encode()).hexdigest()

    if not OUTPUT.exists() or OUTPUT.read_text() != content:
        atomic_write(OUTPUT, content)
        log(f"Generated Sunshine applications: {len(games)} games")

    return digest


def fresh_state(path, max_age=20):
    path = pathlib.Path(path)

    try:
        if not 0 <= time.time() - path.stat().st_mtime <= max_age:
            return {}

        return read_json(path)

    except OSError:
        return {}


def sunshine_idle():
    result = subprocess.run(
        [
            "systemctl", "--user", "show",
            "sunshine.service",
            "-p", "ActiveState",
            "-p", "InvocationID",
            "-p", "MainPID",
            "-p", "ControlGroup",
        ],
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        return False

    properties = dict(
        line.split("=", 1)
        for line in result.stdout.splitlines()
        if "=" in line
    )

    if properties.get("ActiveState") != "active":
        return False

    session = fresh_state("/run/vidar-session/state.json")
    games = fresh_state("/run/vidar-games/state.json")

    if session.get("invocation_id") != properties.get("InvocationID"):
        return False

    if session.get("active_sessions") != 0:
        return False

    if session.get("streaming") is not False:
        return False

    if games.get("game_active") is not False:
        return False

    steam = subprocess.run(
        ["pgrep", "-u", str(os.getuid()), "-x", "steam"],
        stdout=subprocess.DEVNULL,
    )

    if steam.returncode != 1:
        return False

    group = properties.get("ControlGroup", "")

    if not group.startswith("/"):
        return False

    cgroup = pathlib.Path("/sys/fs/cgroup") / group.lstrip("/")

    try:
        processes = set(
            (cgroup / "cgroup.procs").read_text().split()
        )

        for file in cgroup.rglob("cgroup.procs"):
            processes.update(file.read_text().split())

        if processes != {properties.get("MainPID")}:
            return False

    except OSError:
        return False

    return True


def main():
    inventory = read_json(CACHE)

    if "--bootstrap" in sys.argv:
        digest = generate(inventory)
        atomic_write(LOADED, digest)
        return

    for library in LIBRARIES:
        try:
            inventory[str(library)] = scan_library(library)

            log(
                f"{library}: "
                f"{len(inventory[str(library)])} games"
            )

        except (
            OSError,
            ValueError,
            KeyError,
            SyntaxError,
            TypeError,
            subprocess.SubprocessError,
        ) as error:
            log(f"{library}: retaining cached inventory ({error})")

    atomic_write(CACHE, json.dumps(inventory, indent=2) + "\n")

    digest = generate(inventory)

    if HOT_RELOAD:
        return

    if LOADED.exists() and LOADED.read_text() == digest:
        return

    if not sunshine_idle():
        log("Application reload deferred: Vidar is not idle")
        return

    if not sunshine_idle():
        return

    log("Reloading Sunshine applications")

    subprocess.run(
        ["systemctl", "--user", "restart", "sunshine.service"],
        check=True,
    )


if __name__ == "__main__":
    main()

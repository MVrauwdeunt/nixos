import json
import os
import pathlib
import re
import subprocess
import sys
import time

UID = os.getuid()
GAME_STATE = pathlib.Path("/run/vidar-games/state.json")
SCOPE = re.compile(r"app-steam-app([0-9]+)-[0-9]+\.scope")

START_TIMEOUT = 300
SYSTEM_BIN = "/run/current-system/sw/bin/"


def log(message):
    print(message, flush=True)

    try:
        subprocess.run(
            ["logger", "-t", "vidar-application", message],
            timeout=3,
            check=False,
        )

    except (OSError, subprocess.TimeoutExpired):
        pass


def command(*args):
    try:
        return subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=5,
        )

    except (OSError, subprocess.TimeoutExpired):
        return None


def game_present(appid=None):
    result = command(
        "systemctl", "--user", "list-units",
        "--type=scope",
        "--state=active,activating,deactivating",
        "--plain",
        "--no-legend",
        "--no-pager",
        "app-steam-app*.scope",
    )

    scopes_known = (
        result is not None
        and result.returncode == 0
    )

    if scopes_known:
        for line in result.stdout.splitlines():
            fields = line.split()

            if fields:
                match = SCOPE.fullmatch(fields[0])

                if match and (
                    appid is None or match[1] == appid
                ):
                    return True

    try:
        age = time.time() - GAME_STATE.stat().st_mtime

        if not 0 <= age <= 20:
            return None

        state = json.loads(GAME_STATE.read_text())

        if any(
            appid is None or str(game["app_id"]) == appid
            for game in state["games"]
        ):
            return True

        if (
            scopes_known
            and state.get("game_active") is not None
            and state.get("unreadable_processes") == 0
        ):
            return False

    except (OSError, ValueError, KeyError, TypeError):
        pass

    return None


def steam_running():
    result = command(
        "pgrep", "-u", str(UID), "-x", "steam"
    )

    if result is None:
        return None

    if result.returncode == 0:
        return True

    if result.returncode == 1:
        return False

    return None


def big_picture_visible():
    result = command("wmctrl", "-l", "-x")

    if result is None or result.returncode != 0:
        return None

    for line in result.stdout.splitlines():
        fields = line.split(None, 4)

        if (
            len(fields) == 5
            and "steam" in fields[2].casefold()
            and fields[4].casefold().strip() in (
                "steam big picture mode",
                "steam big picture",
            )
        ):
            return True

    return False


def big_picture_status(seen_window):
    window = big_picture_visible()
    game = game_present()
    steam = steam_running()

    if window is True:
        seen_window = True

    if window is True or game is True:
        return True, seen_window

    if steam is False and game is False:
        return False, seen_window

    if (
        seen_window
        and window is False
        and game is False
    ):
        return False, seen_window

    if not seen_window and steam is True:
        return True, seen_window

    return None, seen_window


def main():
    if (
        len(sys.argv) == 3
        and sys.argv[1] == "game"
        and re.fullmatch(r"[1-9][0-9]*", sys.argv[2])
    ):
        appid = sys.argv[2]

    elif sys.argv[1:] == ["bigpicture"]:
        appid = None

    else:
        raise SystemExit(
            "Usage: vidar-application game APPID | bigpicture"
        )

    os.environ.setdefault("DISPLAY", ":0")

    os.environ.setdefault(
        "XAUTHORITY",
        str(pathlib.Path.home() / ".Xauthority"),
    )

    os.environ.setdefault(
        "XDG_RUNTIME_DIR",
        f"/run/user/{UID}",
    )

    os.environ.setdefault(
        "DBUS_SESSION_BUS_ADDRESS",
        f"unix:path=/run/user/{UID}/bus",
    )

    label = (
        f"Steam game {appid}"
        if appid
        else "Steam Big Picture"
    )

    grace = 10 if appid else 25
    launcher = None

    if appid and game_present(appid) is True:
        log(f"Attaching to existing {label}")

    else:
        args = (
            ["-silent", "-applaunch", appid]
            if appid
            else ["-bigpicture"]
        )

        log(f"Launching {label}")

        launcher = subprocess.Popen(
            [
                SYSTEM_BIN + "gamemoderun",
                SYSTEM_BIN + "nvidia-offload",
                SYSTEM_BIN + "steam",
                *args,
            ],
            cwd=pathlib.Path.home(),
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    started = time.monotonic()
    seen = False
    seen_window = False
    missing_since = None

    while True:
        if launcher is not None:
            launcher.poll()

        if appid:
            present = game_present(appid)

        else:
            present, visible = big_picture_status(
                seen_window
            )

            if visible and not seen_window:
                log("Big Picture window detected")

            seen_window = visible

        now = time.monotonic()

        if present is True:
            if not seen:
                log(f"{label} is active")

            seen = True
            missing_since = None

        elif present is False:
            if missing_since is None:
                missing_since = now

            if (
                seen
                and now - missing_since >= grace
            ):
                log(
                    f"{label} has ended; "
                    "closing Sunshine application"
                )
                return 0

            if (
                not seen
                and now - started >= START_TIMEOUT
                and now - missing_since >= grace
            ):
                log(
                    f"{label} did not start "
                    f"within {START_TIMEOUT}s"
                )
                return 1

        else:
            missing_since = None

        time.sleep(2)


if __name__ == "__main__":
    sys.exit(main())

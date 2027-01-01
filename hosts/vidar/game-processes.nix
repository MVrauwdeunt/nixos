{ pkgs, ... }:

let
  observer = pkgs.writeText "vidar-game-processes.py" ''
    import json
    import os
    import pathlib
    import sys
    import time

    path = pathlib.Path("/run/vidar-games/state.json")

    def scan_games():
        groups = {}
        denied = 0

        for proc in pathlib.Path("/proc").iterdir():
            if not proc.name.isdecimal():
                continue

            try:
                if proc.stat().st_uid != os.getuid():
                    continue

                env = (proc / "environ").read_bytes().split(b"\0")

                keys = (
                    b"SteamAppId",
                    b"STEAM_COMPAT_APP_ID",
                    b"SteamGameId"
                )

                tags = dict(
                    item.split(b"=", 1)
                    for item in env
                    if item.startswith(tuple(k + b"=" for k in keys))
                )

                appid = next((
                    tags[key].decode("ascii")
                    for key in keys
                    if key in tags
                    and tags[key].isdigit()
                    and int(tags[key]) not in (0, 7, 753)
                ), None)

                if appid is None:
                    continue

                name = (proc / "comm").read_text(
                    errors="replace"
                ).strip()

                groups.setdefault(appid, []).append({
                    "pid": int(proc.name),
                    "name": name
                })

            except PermissionError:
                try:
                    name = (proc / "comm").read_text().strip()
                except FileNotFoundError:
                    continue
                except OSError:
                    denied += 1
                    continue

                if name not in (
                    "gamemoded",
                    "systemd",
                    "(sd-pam)",
                    "sd-pam",
                    "ssh-agent"
                ):
                    denied += 1
            except (OSError, ValueError):
                continue

        games = [
            {
                "app_id": appid,
                "processes": sorted(processes, key=lambda p: p["pid"])
            }
            for appid, processes in sorted(groups.items())
        ]

        return {
            "game_active": True if games else None if denied else False,
            "games": games,
            "unreadable_processes": denied
        }

    def read_state(filename, max_age=None):
        try:
            file = pathlib.Path(filename)

            if max_age is not None:
                age = time.time() - file.stat().st_mtime
                if not 0 <= age <= max_age:
                    return {}

            data = json.loads(file.read_text())
            return data if isinstance(data, dict) else {}

        except (OSError, ValueError):
            return {}

    if "--status" in sys.argv:
        stream = read_state("/run/vidar-session/state.json")
        game = read_state("/run/vidar-games/state.json", 20)

        streaming = stream.get("streaming")
        active = game.get("game_active")

        if streaming is True:
            state = "streaming"
        elif streaming is False and active is True:
            state = "disconnected"
        elif streaming is False and active is False:
            state = "idle"
        else:
            state = "unknown"

        print(json.dumps({
            "state": state,
            "streaming": streaming,
            "active_sessions": stream.get("active_sessions"),
            "game_active": active,
            "games": game.get("games"),
            "unreadable_processes": game.get("unreadable_processes")
        }, indent=2))

        sys.exit(0)

    previous = None

    while True:
        state = scan_games()

        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state) + "\n")
        tmp.replace(path)

        if state != previous:
            print(json.dumps(state), flush=True)
            previous = state

        time.sleep(5)
  '';

  statusCommand = pkgs.writeShellScriptBin "vidar-session-status" ''
    exec ${pkgs.python3}/bin/python3 ${observer} --status
  '';

in
{
  environment.systemPackages = [ statusCommand ];

  systemd.services.vidar-game-processes = {
    description = "Vidar Steam Game Process Detection";
    wantedBy = [ "multi-user.target" ];

    serviceConfig = {
      User = "gaming";
      ExecStart = "${pkgs.python3}/bin/python3 ${observer}";

      RuntimeDirectory = "vidar-games";
      RuntimeDirectoryMode = "0755";
      UMask = "0022";

      NoNewPrivileges = true;
      PrivateNetwork = true;
      PrivateTmp = true;
      ProtectSystem = "strict";
      ProtectHome = true;

      Restart = "on-failure";
      RestartSec = "3s";
    };
  };
}

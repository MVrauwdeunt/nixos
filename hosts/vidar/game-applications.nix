{ config, lib, pkgs, ... }:

let
  python = pkgs.python3.withPackages (ps: [
    ps.vdf
  ]);

  appsFile = "/home/gaming/.config/sunshine/vidar-apps.json";

  baseApps = pkgs.writeText "vidar-base-apps.json" (
    builtins.toJSON {
      env = {};

      apps = [
        {
          name = "Desktop";
          image-path = "desktop.png";
        }
        {
          name = "Steam Big Picture";
          detached = [
            "setsid /run/current-system/sw/bin/gamemoderun /run/current-system/sw/bin/nvidia-offload /run/current-system/sw/bin/steam -bigpicture"
          ];
          image-path = "steam.png";
        }
      ];
    }
  );

  hotReload = lib.versionAtLeast
    config.services.sunshine.package.version
    "2026.1014.123301";

  runner = pkgs.writeShellScript "vidar-game-applications" ''
    export PATH=${lib.makeBinPath [
      pkgs.systemd
      pkgs.procps
      pkgs.util-linux
    ]}:$PATH

    exec ${python}/bin/python3 \
      ${./scripts/game-applications.py} \
      ${baseApps} \
      ${appsFile} \
      ${if hotReload then "hot" else "legacy"} \
      "$@"
  '';

in
{
  services.sunshine.settings.file_apps = appsFile;

  systemd.user.services.sunshine.serviceConfig.ExecStartPre =
    lib.mkBefore [ "${runner} --bootstrap" ];

  systemd.user.services.vidar-game-applications = {
    description = "Vidar Automatic Steam Game Applications";

    unitConfig.ConditionUser = "gaming";

    serviceConfig = {
      Type = "oneshot";
      ExecStart = runner;
      TimeoutStartSec = "90s";
      UMask = "0077";
    };
  };

  systemd.user.timers.vidar-game-applications = {
    description = "Synchronize Vidar Steam Game Applications";

    wantedBy = [ "timers.target" ];

    unitConfig.ConditionUser = "gaming";

    timerConfig = {
      OnStartupSec = "30s";
      OnUnitInactiveSec = "15min";
      AccuracySec = "5s";
    };
  };
}

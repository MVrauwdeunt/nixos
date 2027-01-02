{ config, lib, pkgs, ... }:

let
  cfg = config.my.vidar.steam;

  python = pkgs.python3.withPackages (ps: [
    ps.vdf
  ]);
in
{
  options.my.vidar.steam.libraries = lib.mkOption {
    type = lib.types.listOf lib.types.str;
    default = [];
    description = "Automatically registered Steam libraries.";
  };

  options.my.vidar.steam.libraryLabels = lib.mkOption {
    type = lib.types.attrsOf lib.types.str;
    default = {};
    description = "Declarative Steam library display names.";
  };

  config = {
    programs.gamemode.enable = true;

    users.users.gaming.extraGroups = [ "gamemode" ];

    programs.steam = {
      enable = true;

      extraCompatPackages = [
        pkgs.proton-ge-bin
      ];

      protontricks.enable = true;

      remotePlay.openFirewall = false;
      dedicatedServer.openFirewall = false;
      localNetworkGameTransfers.openFirewall = false;
    };

    hardware.graphics.enable32Bit = true;

    environment.systemPackages = with pkgs; [
      mangohud
    ];

    my.vidar.steam.libraries = [
      "/mnt/games/steam"
    ];

    my.vidar.steam.libraryLabels = {
      "/mnt/games/steam" = "Hoenir";
    };

    systemd.user.services.vidar-steam-library =
      lib.mkIf (cfg.libraries != []) {
        description = "Vidar Steam Library Synchronization";

        unitConfig.ConditionUser = "gaming";

        path = [ pkgs.util-linux ];

        environment.VIDAR_STEAM_LIBRARIES =
          builtins.toJSON cfg.libraries;

        environment.VIDAR_STEAM_LIBRARY_LABELS =
          builtins.toJSON cfg.libraryLabels;

        serviceConfig = {
          Type = "oneshot";
          ExecStart =
            "${python}/bin/python3 ${./scripts/steam-library.py}";

          UMask = "0077";
          NoNewPrivileges = true;
          TimeoutStartSec = "30s";
        };
      };

    systemd.user.timers.vidar-steam-library =
      lib.mkIf (cfg.libraries != []) {
        description = "Synchronize Vidar Steam Libraries";

        wantedBy = [ "timers.target" ];

        unitConfig.ConditionUser = "gaming";

        timerConfig = {
          OnStartupSec = "10s";
          OnUnitInactiveSec = "2min";
          Unit = "vidar-steam-library.service";
        };
      };
  };
}

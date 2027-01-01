{ pkgs, ... }:

let
  controller = "${pkgs.python3}/bin/python3 ${./scripts/game-pause.py}";
in
{
  systemd.services.vidar-game-pause = {
    description = "Vidar automatic Steam game pause and resume";

    wantedBy = [ "multi-user.target" ];

    after = [
      "vidar-session-manager.service"
      "vidar-game-processes.service"
    ];

    path = [ pkgs.systemd ];

    environment.VIDAR_PAUSE_DELAY = "30";

    serviceConfig = {
      User = "gaming";
      ExecStart = controller;
      ExecStopPost = "${controller} --recover";

      RuntimeDirectory = "vidar-game-pause";
      RuntimeDirectoryMode = "0755";
      RuntimeDirectoryPreserve = "yes";

      UMask = "0022";
      NoNewPrivileges = true;
      PrivateNetwork = true;
      PrivateTmp = true;
      ProtectSystem = "strict";
      ProtectHome = false;
      InaccessiblePaths = [ "/home" "/root" ];

      Restart = "on-failure";
      RestartSec = "3s";
    };
  };
}

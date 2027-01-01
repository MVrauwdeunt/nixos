{ pkgs, ... }:

let
  observer = ./scripts/session-observer.py;
in
{
  systemd.services.vidar-session-manager = {
    description = "Vidar Sunshine Session Manager";
    wantedBy = [ "multi-user.target" ];

    path = [ pkgs.systemd ];

    serviceConfig = {
      ExecStart = "${pkgs.python3}/bin/python3 ${observer}";
      DynamicUser = true;
      SupplementaryGroups = [ "systemd-journal" ];
      RuntimeDirectory = "vidar-session";
      NoNewPrivileges = true;
      PrivateNetwork = true;
      Restart = "on-failure";
      RestartSec = "3s";
    };
  };
}

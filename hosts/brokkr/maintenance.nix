{ config, pkgs, ... }:

let
  maintenance = pkgs.writeShellApplication {
    name = "brokkr-nix-maintenance";

    runtimeInputs = [
      config.nix.package
      pkgs.python3
    ];

    text = ''
      exec python3 ${./nix-maintenance.py} "$@"
    '';
  };
in
{
  # Provide a safe interactive maintenance preview.
  environment.systemPackages = [
    maintenance
  ];

  # Retain useful logs without unlimited disk growth.
  services.journald.extraConfig = "SystemMaxUse=500M";

  systemd.services.brokkr-nix-maintenance = {
    description = "Brokkr Nix generation retention and store maintenance";

    serviceConfig = {
      Type = "oneshot";
      User = "root";
      Group = "root";

      ExecStart = "${maintenance}/bin/brokkr-nix-maintenance --apply";

      TimeoutStartSec = "2h";

      Nice = 15;
      IOSchedulingClass = "idle";
      CPUWeight = 20;
      IOWeight = 20;
    };
  };

  systemd.timers.brokkr-nix-maintenance = {
    description = "Weekly Brokkr Nix store maintenance";

    wantedBy = [ "timers.target" ];

    timerConfig = {
      OnCalendar = "Mon *-*-* 06:35:00";

      # Avoid unexpected maintenance immediately after boot.
      Persistent = false;

      RandomizedDelaySec = "5min";
    };
  };
}

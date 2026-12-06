{ config, pkgs, ... }:

let

  runner = config.systemd.services.forgejo-runner;

  imageMaintenance = pkgs.writeShellApplication {
    name = "brokkr-image-maintenance";

    runtimeInputs = [
      pkgs.python3
      pkgs.podman
    ];

    text = ''
      exec python3 -B ${./image-maintenance.py} \
        --history ${./ci-images.json} "$@"
    '';
  };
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
    imageMaintenance
  ];

  # Retain useful logs without unlimited disk growth.
  services.journald.settings.Journal.SystemMaxUse = "500M";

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

  # Maintain only the dedicated rootless CI image store.
  systemd.services.brokkr-image-maintenance = {
    description = "Remove obsolete Brokkr CI images";

    inherit (runner) requires;

    after = runner.requires ++ [
      "forgejo-runner.service"
      "brokkr-nix-maintenance.service"
    ];

    environment = {
      inherit (runner.environment)
        HOME
        XDG_RUNTIME_DIR
        DBUS_SESSION_BUS_ADDRESS;
    };

    serviceConfig = {
      Type = "oneshot";

      inherit (runner.serviceConfig)
        User
        Group
        WorkingDirectory;

      ExecStart = "${imageMaintenance}/bin/brokkr-image-maintenance --apply";

      TimeoutStartSec = "10min";
      Nice = 15;
      IOSchedulingClass = "idle";
      CPUWeight = 20;
      IOWeight = 20;
      UMask = "0077";
    };
  };

  systemd.timers.brokkr-image-maintenance = {
    description = "Weekly Brokkr CI image maintenance";

    wantedBy = [ "timers.target" ];

    timerConfig = {
      OnCalendar = "Mon *-*-* 07:15:00";
      Persistent = false;
      RandomizedDelaySec = "5min";
    };
  };
}

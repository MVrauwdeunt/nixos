{ pkgs, ... }:

{
  systemd.services.brokkr-cd-controller = {
    description = "Brokkr Continuous Delivery Controller";

    wants = [
      "network-online.target"
      "tailscaled.service"
    ];

    after = [
      "network-online.target"
      "tailscaled.service"
      "dnsmasq.service"
    ];

    path = [
      pkgs.systemd
      pkgs.git
      pkgs.jq
      pkgs.coreutils
      pkgs.util-linux
    ];

    script = ''
      exec ${pkgs.bash}/bin/bash ${../../cd/controller.sh}
    '';

    serviceConfig = {
      Type = "oneshot";

      # Root is required to orchestrate system services.
      User = "root";
      Group = "root";

      StateDirectory = "brokkr-cd-controller";
      StateDirectoryMode = "0700";

      WorkingDirectory = "/var/lib/brokkr-cd-controller";

      UMask = "0077";
      TimeoutStartSec = "7h";

      NoNewPrivileges = true;
      PrivateTmp = true;
      ProtectSystem = "strict";
      ProtectHome = true;

      InaccessiblePaths = [
        "-/run/secrets"
        "-/run/secrets.d"
        "-/run/credentials"
        "-/var/lib/sops-nix"
        "-/var/lib/forgejo-runner"
      ];
    };
  };

  systemd.timers.brokkr-cd-controller = {
    description = "Check for new CD release candidates";

    # Enable automatic startup after acceptance testing.

    timerConfig = {
      OnCalendar = "minutely";
      AccuracySec = "5s";
      Persistent = false;

      Unit = "brokkr-cd-controller.service";
    };
  };
}

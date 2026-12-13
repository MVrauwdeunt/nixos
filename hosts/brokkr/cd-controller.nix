{ config, pkgs, ... }:

{

  sops.secrets."cd-promotion-netrc" = {
    owner = "root";
    mode = "0400";
  };

  systemd.services."brokkr-cd-promote@" = {
    description = "Promote published release %i";

    path = [
      config.nix.package
      pkgs.git
      pkgs.jq
      pkgs.python3
      pkgs.coreutils
      pkgs.bash
    ];

    serviceConfig = {
      Type = "oneshot";
      DynamicUser = true;
      StateDirectory = "brokkr-cd-promoter";
      StateDirectoryMode = "0700";

      LoadCredential = [
        "netrc:${config.sops.secrets."cd-promotion-netrc".path}"
        "manifest:/var/lib/brokkr-cd-publisher/published/%i.json"
      ];

      ProtectSystem = "strict";
      ProtectHome = true;
      PrivateTmp = true;
      NoNewPrivileges = true;
      UMask = "0077";
      TimeoutStartSec = "1h";

      ExecStart = "${pkgs.writeShellScript "cd-promote" ''
        set -euo pipefail

        work=$(mktemp -d "$STATE_DIRECTORY/promote.XXXXXX")
        trap 'rm -rf -- "$work"' EXIT

        export HOME="$work"
        export GIT_TERMINAL_PROMPT=0

        ln -s "$CREDENTIALS_DIRECTORY/netrc" "$HOME/.netrc"

        git init --quiet "$work/repo"
        cd "$work/repo"

        git remote add origin \
          https://forgejo.fiordland-gar.ts.net/zanbee/nixos.git

        mkdir cd
        cp ${../../cd/validate-release.py} cd/validate-release.py
        cp ${../../cd/cache-signing.pub} cd/cache-signing.pub

        bash ${../../cd/promote-release.sh} \
          "$1" "$CREDENTIALS_DIRECTORY/manifest" --promote
      ''} %i";
    };
  };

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

    wantedBy = [ "timers.target" ];

    timerConfig = {
      OnCalendar = "minutely";
      AccuracySec = "5s";
      Persistent = false;

      Unit = "brokkr-cd-controller.service";
    };
  };
}

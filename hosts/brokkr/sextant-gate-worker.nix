{ config, inputs, pkgs, ... }:

let
  gate = import ../../pkgs/sextant-gate-runner.nix {
    inherit inputs pkgs;
  };

  state = "/var/lib/sextant-gate";
  publisherState = "/var/lib/brokkr-cd-publisher";

  build = pkgs.writeShellScript "sextant-build" ''
    exec ${pkgs.bash}/bin/bash ${../../cd/sextant-build.sh} "$@"
  '';
in
{
  users.groups.sextant-gate = {};

  users.users.sextant-gate = {
    isSystemUser = true;
    group = "sextant-gate";
    home = state;
    createHome = false;
    shell = "${pkgs.shadow}/bin/nologin";
    hashedPassword = "!";
  };

  sops.secrets = {
    sextant-gate-netrc = {
      owner = "root";
      group = "root";
      mode = "0400";
      restartUnits = [ "sextant-gate-worker.service" ];
    };

    sextant-gate-environment = {
      owner = "root";
      group = "root";
      mode = "0400";
      restartUnits = [ "sextant-gate-worker.service" ];
    };
  };

  systemd.services.sextant-gate-worker = {
    description = "Sextant pull worker (no network listener)";

    wantedBy = [ "multi-user.target" ];

    wants = [
      "network-online.target"
      "tailscaled.service"
    ];

    after = [
      "network-online.target"
      "tailscaled.service"
      "dnsmasq.service"
      "sextant-publisher.socket"
    ];

    requires = [ "sextant-publisher.socket" ];

    path = [
      config.nix.package
      pkgs.git
      pkgs.bash
      pkgs.coreutils
      pkgs.jq
      pkgs.python3
      pkgs.cacert
    ];

    environment = {
      HOME = state;
      NIX_REMOTE = "daemon";
      GIT_TERMINAL_PROMPT = "0";

      ASGARD_BUILD_HOSTS = "${../../cd/build-hosts.sh}";
      ASGARD_PUBLISH_CLIENT = "${../../cd/sextant-publish-client.py}";

      NIX_CONFIG = ''
        max-jobs = 2
        cores = 2
        sandbox = true
        require-sigs = true
      '';
    };

    script = ''
      set -euo pipefail

      ln -sfn "$CREDENTIALS_DIRECTORY/netrc" "$HOME/.netrc"

      exec ${gate}/bin/gate-runner \
        --pull-url https://sextant-gate.fiordland-gar.ts.net \
        --remote https://forgejo.fiordland-gar.ts.net/zanbee/asgard-fleet.git \
        --branch main \
        --workdir ${state}/overlay \
        --eval-timeout 105 \
        --eval-workers 1 \
        --chunk-size 5 \
        --package-index-dir off \
        --publish-command ${build}
    '';

    serviceConfig = {
      User = "sextant-gate";
      Group = "sextant-gate";

      StateDirectory = "sextant-gate";
      StateDirectoryMode = "0700";
      WorkingDirectory = state;

      EnvironmentFile =
        config.sops.secrets.sextant-gate-environment.path;

      LoadCredential = [
        "netrc:${config.sops.secrets.sextant-gate-netrc.path}"
      ];

      Restart = "on-failure";
      RestartSec = "10s";

      UMask = "0077";
      NoNewPrivileges = true;
      PrivateTmp = true;
      ProtectSystem = "strict";
      ProtectHome = true;

      InaccessiblePaths = [
        "-/var/lib/forgejo-runner"
        "-/var/lib/brokkr-cd"
        "-/var/lib/brokkr-cd-publisher"
        "-/var/lib/brokkr-cd-handoff"
        "-/var/lib/sops-nix"
        "-/run/secrets"
        "-/run/secrets.d"
      ];
    };
  };

  # Local IPC only. No TCP or HTTP listener.
  systemd.sockets.sextant-publisher = {
    description = "Sextant cache publisher Unix socket";

    wantedBy = [ "sockets.target" ];

    socketConfig = {
      ListenStream = "/run/sextant-publisher.sock";

      SocketMode = "0660";
      SocketUser = "root";
      SocketGroup = "sextant-gate";

      Accept = true;
      MaxConnections = 1;
      RemoveOnStop = true;
    };
  };

  systemd.services."sextant-publisher@" = {
    description = "Sign and publish a Sextant release using the existing cache publisher";

    path = [
      config.nix.package
      pkgs.bash
      pkgs.coreutils
      pkgs.jq
      pkgs.openssh
      pkgs.rsync
      pkgs.util-linux
      pkgs.cacert
    ];

    environment = {
      HOME = publisherState;
      NIX_REMOTE = "daemon";

      ASGARD_PUBLISH_CACHE = "${../../cd/publish-cache.sh}";
      ASGARD_CACHE_KNOWN_HOSTS = "${./cache-known-hosts}";
      ASGARD_CACHE_PUBLIC_KEY = "${../../cd/cache-signing.pub}";
    };

    serviceConfig = {
      Type = "oneshot";

      User = "cd-publisher";
      Group = "cd-publisher";

      StateDirectory = "brokkr-cd-publisher";
      StateDirectoryMode = "0700";
      WorkingDirectory = publisherState;

      StandardInput = "socket";
      StandardOutput = "socket";
      StandardError = "journal";

      LoadCredential = [
        "upload-key:${config.sops.secrets."cd-cache-upload-key".path}"
        "signing-key:${config.sops.secrets."cd-cache-signing-key".path}"
      ];

      ExecStart =
        "${pkgs.bash}/bin/bash ${../../cd/sextant-publish-socket.sh}";

      TimeoutStartSec = "4h";

      UMask = "0077";
      NoNewPrivileges = true;
      PrivateTmp = true;
      ProtectSystem = "strict";
      ProtectHome = true;

      InaccessiblePaths = [
        "-/var/lib/forgejo-runner"
        "-/var/lib/brokkr-cd"
        "-/var/lib/brokkr-cd-handoff"
        "-/var/lib/sextant-gate"
        "-/var/lib/sops-nix"
      ];
    };
  };
}

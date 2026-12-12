{ config, pkgs, ... }:

let
  publisherUser = "cd-publisher";
  stateDir = "/var/lib/brokkr-cd-publisher";
  handoffDir = "/var/lib/brokkr-cd-handoff";
in
{
  # Dedicated unprivileged publisher account.
  users.groups.cd-publisher = {};

  users.users.cd-publisher = {
    isSystemUser = true;
    group = publisherUser;
    description = "Brokkr Continuous Delivery Publisher";
    home = stateDir;
    createHome = false;
    shell = pkgs.shadow + "/bin/nologin";
    hashedPassword = "!";
    extraGroups = [];
  };

  # Builder writes manifests; publisher can only read them.
  systemd.tmpfiles.rules = [
    "d ${handoffDir} 2750 cd-builder cd-publisher -"
  ];

  systemd.services.brokkr-cd-build.serviceConfig.ReadWritePaths = [
    handoffDir
  ];

  # Manual publication of an explicitly selected revision.
  systemd.services."brokkr-cd-publish@" = {
    description = "Publish signed NixOS closures for revision %i";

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
      config.nix.package
      pkgs.coreutils
      pkgs.jq
      pkgs.openssh
      pkgs.rsync
      pkgs.util-linux
      pkgs.cacert
    ];

    environment = {
      HOME = stateDir;
      NIX_REMOTE = "daemon";
    };

    serviceConfig = {
      Type = "oneshot";
      User = publisherUser;
      Group = publisherUser;

      StateDirectory = "brokkr-cd-publisher";
      StateDirectoryMode = "0700";
      WorkingDirectory = stateDir;

      LoadCredential = [
        "upload-key:${config.sops.secrets."cd-cache-upload-key".path}"
        "signing-key:${config.sops.secrets."cd-cache-signing-key".path}"
      ];

      ExecStart = ''
        ${pkgs.bash}/bin/bash \
          ${../../cd/publish-cache.sh} \
          %i \
          ${./cache-known-hosts} \
          ${../../cd/cache-signing.pub}
      '';

      UMask = "0077";
      TimeoutStartSec = "4h";
      Nice = 10;

      NoNewPrivileges = true;
      PrivateTmp = true;
      ProtectSystem = "strict";
      ProtectHome = true;

      ReadOnlyPaths = [
        handoffDir
      ];

      InaccessiblePaths = [
        "/var/lib/forgejo-runner"
        "/var/lib/brokkr-cd"
      ];
    };
  };
}

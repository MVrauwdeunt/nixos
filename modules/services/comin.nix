{ config, lib, pkgs, inputs, ... }:

let
  cfg = config.my.cd.comin;

  cacheUrl = "https://nix-cache.fiordland-gar.ts.net";

  publicKey = lib.removeSuffix "\n" (
    builtins.readFile ../../cd/cache-signing.pub
  );
in
{
  imports = [
    inputs.comin.nixosModules.comin
  ];

  options.my.cd.comin = {
    enable = lib.mkEnableOption "Asgard pull-based deployments";

    confirmationMode = lib.mkOption {
      type = lib.types.enum [
        "manual"
        "without"
      ];
      default = "without";
      description = "Deployment confirmation mode.";
    };
  };

  config = lib.mkIf cfg.enable {
    # Extend the existing binary cache configuration.
    nix.settings = {
      extra-substituters = [
        "${cacheUrl}?priority=10"
      ];

      extra-trusted-public-keys = [
        publicKey
      ];

      require-sigs = true;
    };

    services.comin = {
      enable = true;

      package = inputs.comin.packages.${pkgs.stdenv.hostPlatform.system}.default;

      hostname = config.networking.hostName;
      repositoryType = "flake";

      remotes = [
        {
          name = "origin";
          url = "https://forgejo.fiordland-gar.ts.net/zanbee/nixos.git";

          branches = {
            main = {
              name = "production";
              operation = "switch";
            };

            testing.name = "";
          };

          poller.period = 60;
        }
      ];

      buildConfirmer.mode = "without";
      deployConfirmer.mode = cfg.confirmationMode;

      exporter = {
        listen_address = "127.0.0.1";
        port = 4243;
        openFirewall = false;
      };
    };

    systemd.services.comin = {
      wants = [
        "network-online.target"
        "tailscaled.service"
      ];

      after = [
        "network-online.target"
        "tailscaled.service"
      ];

      # Restrict normal builds to binary substitution.
      environment.NIX_CONFIG = ''
        max-jobs = 0
        builders =
        fallback = false
        always-allow-substitutes = true
        narinfo-cache-negative-ttl = 0
        require-sigs = true
        substituters = ${cacheUrl}
        trusted-public-keys = ${publicKey}
      '';
    };
  };
}

{ config, lib, pkgs, ... }:

let
  cfg = config.apps.overlook;

  yaml = pkgs.formats.yaml {};

  hasExtraConfig = cfg.extraSources != {} || cfg.mcp.enable;

  extraConfig = yaml.generate "overlook-extra.yaml" {
    sources = cfg.extraSources;
    mcp = cfg.mcp.enable;
  };
in
{
  imports = [
    (import ./common.nix {
      name = "overlook";
      inherit (cfg) image;

      port = 18080;
      containerPort = 8080;
      bindAddress = "127.0.0.1";

      dataDir = "/var/lib/overlook";
      mountConfig = false;

      tailscaleDefault = true;

      directoryMode = "0750";
      directoryOwner = "65532";
      directoryGroup = "65532";

      usePuidPgid = false;
      disableHealthcheck = false;

      extraVolumes = [
        "${cfg.dataDir}:/etc/overlook:ro"
      ] ++ lib.optional hasExtraConfig
        "/run/overlook/overlook.yaml:/etc/overlook/overlook.yaml:ro";

      extraOptions = [
        "--read-only"
        "--cap-drop=ALL"
        "--security-opt=no-new-privileges"
        "--dns=10.88.0.1"
      ];
    })
  ];

  options.apps.overlook = {
    image = lib.mkOption {
      type = lib.types.str;
      default = "ghcr.io/bnlqn/overlook:0.8.1@sha256:687f921a0b37264f8af921fbcbb6b02fcf3a6eca302df71e38705589fd11d41d";
      description = "Overlook container image.";
    };

    mcp.enable = lib.mkEnableOption "Overlook read-only MCP server";

    extraSources = lib.mkOption {
      type = lib.types.attrsOf yaml.type;
      default = {};
      description = "Declarative Overlook source configuration.";
    };
  };

  config = lib.mkIf (cfg.enable && hasExtraConfig) {
    systemd.services.podman-overlook = {
      restartTriggers = [ extraConfig ];

      serviceConfig = {
        RuntimeDirectory = "overlook";
        RuntimeDirectoryMode = "0700";
      };

      # Merge declarative sources without modifying persistent configuration.
      preStart = lib.mkAfter ''
        umask 077

        ${pkgs.yq-go}/bin/yq eval-all \
          'select(fileIndex == 0) * select(fileIndex == 1)' \
          "${cfg.dataDir}/overlook.yaml" \
          "${extraConfig}" \
          > /run/overlook/overlook.yaml

        chown 65532:65532 /run/overlook/overlook.yaml
        chmod 0400 /run/overlook/overlook.yaml
      '';
    };
  };
}

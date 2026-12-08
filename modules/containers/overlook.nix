{ config, lib, ... }:

let
  cfg = config.apps.overlook;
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
      ];

      extraOptions = [
        "--read-only"
        "--cap-drop=ALL"
        "--security-opt=no-new-privileges"
        "--dns=100.100.100.100"
      ];
    })
  ];

  options.apps.overlook.image = lib.mkOption {
    type = lib.types.str;
    default = "ghcr.io/bnlqn/overlook:0.8.1@sha256:687f921a0b37264f8af921fbcbb6b02fcf3a6eca302df71e38705589fd11d41d";
    description = "Overlook container image.";
  };
}

{ config, lib, ... }:

let
  cfg = config.apps.hyperion;
in
{
  imports = [
    (import ./common.nix {
      name = "hyperion";

      image = "ghcr.io/trueforge-org/hyperion-ng:2.2.1";

      port = 8090;

      publishedPorts = [];
      bridgeNetwork = false;

      dataDir = "/var/lib/hyperion";
      configMount = "/config";

      directoryOwner = "568";
      directoryGroup = "568";
      directoryMode = "0750";

      usePuidPgid = false;
      disableHealthcheck = false;

      extraOptions = [
        "--network=host"
        "--device=${cfg.captureDevice}:/dev/video0"
        "--group-add=${toString config.users.groups.video.gid}"
      ];
    })
  ];

  options.apps.hyperion.captureDevice = lib.mkOption {
    type = lib.types.str;
    default = "/dev/video0";
    description = "V4L2 capture device passed to Hyperion.";
  };

  config = lib.mkIf cfg.enable {
    networking.firewall = lib.mkIf cfg.openFirewall {
      allowedTCPPorts = [
        8092
        19400
        19444
        19445
      ];

      allowedUDPPorts = [
        1900
        5353
      ];
    };
  };
}

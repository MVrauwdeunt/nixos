
{ config, lib, ... }:

let
  cfg = config.apps.lubelogger;
in
{
  imports = [
    (import ./common.nix {
      name = "lubelogger";

      image = "docker.io/hargata/lubelogger:v1.7.5@sha256:cdfd841eea84b652cca5401dc7edfca9f400970ab472025246f92323b2ce36e1";

      port = 8082;
      containerPort = 8080;
      bindAddress = "127.0.0.1";

      tailscaleDefault = true;

      mountConfig = false;

      directoryOwner = "root";
      directoryGroup = "root";

      usePuidPgid = false;
      disableHealthcheck = false;

      extraVolumes = [
        "${config.apps.lubelogger.dataDir}/data:/App/data"
        "${config.apps.lubelogger.dataDir}/keys:/root/.aspnet/DataProtection-Keys"
      ];

      extraOptions = [
        "--security-opt=no-new-privileges"
      ];
    })
  ];

  options.apps.lubelogger.image = lib.mkOption {
    type = lib.types.str;
    default = "docker.io/hargata/lubelogger:v1.7.5@sha256:cdfd841eea84b652cca5401dc7edfca9f400970ab472025246f92323b2ce36e1";
    description = "LubeLogger container image.";
  };

  config = lib.mkIf cfg.enable {
    virtualisation.oci-containers.backend = "podman";

    virtualisation.oci-containers.containers.lubelogger.image =
      lib.mkForce cfg.image;

    systemd.tmpfiles.rules = [
      "d ${cfg.dataDir}/data 0755 root root -"
      "d ${cfg.dataDir}/keys 0700 root root -"
    ];

    systemd.services.podman-lubelogger = {
      after = [ "network-online.target" ];
      wants = [ "network-online.target" ];
    };
  };
}


{ config, lib, ... }:

let
  cfg = config.apps.jellyfin;
in
{
  imports = [
    (import ./common.nix {
      name = "jellyfin";
      image = "docker.io/jellyfin/jellyfin:12.4@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771";

      port = 8096;
      bindAddress = "0.0.0.0";
      tailscaleDefault = true;
      networks = [ "arr-internal" ];
      usePuidPgid = false;
    })
  ];

  options.apps.jellyfin = {
    mediaDir = lib.mkOption {
      type = lib.types.str;
      default = "/mnt/shares/Media";
    };

    enableHardwareAcceleration = lib.mkOption {
      type = lib.types.bool;
      default = true;
    };
  };

  config = lib.mkIf cfg.enable {
    virtualisation.oci-containers.containers.jellyfin = {
      volumes = [
        "${cfg.mediaDir}:/media:ro"
        "${cfg.mediaDir}/Discover:/media/Discover:rw"
      ];

      extraOptions = [
        "--group-add=303"
      ] ++ lib.optionals cfg.enableHardwareAcceleration [
        "--device=/dev/dri/renderD128:/dev/dri/renderD128"
      ];
    };
  };
}

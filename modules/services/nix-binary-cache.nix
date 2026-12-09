{ config, lib, pkgs, ... }:

let
  cfg = config.my.nixBinaryCache;
  cacheRoot = "${cfg.mountPoint}/public";
in
{
  options.my.nixBinaryCache = {
    enable = lib.mkEnableOption "Static Nix binary cache";

    mountPoint = lib.mkOption {
      type = lib.types.str;
      default = "/srv/nix-cache";
      description = "Dedicated binary cache storage mountpoint.";
    };

    port = lib.mkOption {
      type = lib.types.port;
      default = 8091;
      description = "Local HTTP port for the binary cache.";
    };
  };

  config = lib.mkIf cfg.enable {

    # Prepare the cache only when its storage is mounted.
    systemd.services.nix-cache-prepare = {
      description = "Prepare Nix binary cache storage";
      wantedBy = [ "multi-user.target" ];
      before = [ "nginx.service" ];

      unitConfig.ConditionPathIsMountPoint = cfg.mountPoint;

      serviceConfig = {
        Type = "oneshot";
        RemainAfterExit = true;
      };

      script = ''
        ${pkgs.coreutils}/bin/install \
          -d -m 0755 "${cacheRoot}"
      '';
    };

    # Reuse the existing native Nginx service.
    services.nginx = {
      enable = true;

      virtualHosts."nix-cache" = {
        listen = [
          {
            addr = "127.0.0.1";
            inherit (cfg) port;
          }
        ];

        root = cacheRoot;

        locations."/" = {
          extraConfig = ''
            autoindex off;
            disable_symlinks on;
            try_files $uri =404;

            limit_except GET {
              deny all;
            }
          '';
        };
      };
    };
  };
}

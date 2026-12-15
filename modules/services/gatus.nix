{ config, lib, ... }:

let
  cfg = config.services.gatus;
in
{
  options.services.gatus.tailscale = {
    enable = lib.mkEnableOption "Gatus Tailscale Service";

    serviceName = lib.mkOption {
      type = lib.types.str;
      default = "gatus";
      description = "Tailscale service name.";
    };
  };

  config = lib.mkIf cfg.enable {

    services.gatus = {
      openFirewall = lib.mkDefault false;

      settings = {
        web = {
          address = lib.mkDefault "127.0.0.1";
          port = lib.mkDefault 8085;
        };

        storage = {
          type = lib.mkDefault "sqlite";
          path = lib.mkDefault "/var/lib/gatus/data.db";
          caching = lib.mkDefault true;
        };

        ui = {
          title = lib.mkDefault "Asgard Status";
          header = lib.mkDefault "Asgard";
          dashboard-heading = lib.mkDefault "The Nine Realms";
          dashboard-subheading =
            lib.mkDefault "Infrastructure and service health";
        };
      };
    };

    # Expose Gatus through the shared Tailscale Services module.
    my.tailscaleServices.local.gatus =
      lib.mkIf cfg.tailscale.enable {
        enable = true;
        inherit (cfg.tailscale) serviceName;
        port = cfg.settings.web.port;
        systemdUnit = "gatus.service";
      };
  };
}

{ config, lib, inputs, ... }:

let
  cfg = config.services.gatus.inventory;

  # Use the current configuration for the local host.
  # Read other hosts through the existing flake outputs.
  getHostConfig = host:
    if host == config.networking.hostName then
      config
    else
      inputs.self.nixosConfigurations.${host}.config;

  # Discover enabled container applications.
  getApps = hostConfig:
    lib.mapAttrsToList
      (name: app: {
        serviceName = app.tailscale.serviceName or name;
      })
      (lib.filterAttrs
        (_: app:
          (app.enable or false)
          && (app.tailscale.enable or false)
          && (app ? port))
        (hostConfig.apps or {}));

  # Discover enabled native Tailscale Services.
  getLocalServices = hostConfig:
    lib.mapAttrsToList
      (_: service: {
        inherit (service) serviceName;
      })
      (lib.filterAttrs
        (_: service: service.enable)
        (hostConfig.my.tailscaleServices.local or {}));

  # Generate a monitoring endpoint.
  mkEndpoint = host: service:
    let
      name = service.serviceName;
      override = cfg.overrides.${name} or {};
    in
    {
      inherit name;

      group = lib.toUpper host;

      url =
        "https://${name}.${cfg.tailnetDomain}"
        + (override.path or "/");

      interval = override.interval or "60s";

      client = {
        timeout = "10s";
        ignore-redirect = true;
        insecure = false;
      };

      conditions =
        (override.statusConditions or [
          "[STATUS] >= 200"
          "[STATUS] < 400"
        ])
        ++ [
          "[RESPONSE_TIME] < 5000"
          "[CERTIFICATE_EXPIRATION] > 168h"
        ];
    };

  # Collect all exposed services from a host.
  getEndpoints = host:
    let
      hostConfig = getHostConfig host;

      services =
        (getApps hostConfig)
        ++ (getLocalServices hostConfig);

      enabledServices = builtins.filter
        (service:
          !(builtins.elem service.serviceName cfg.exclude))
        services;
    in
    map (mkEndpoint host) enabledServices;

in
{
  options.services.gatus.inventory = {
    enable = lib.mkEnableOption "Automatic Gatus service inventory";

    hosts = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [];
      description = "NixOS hosts to monitor.";
    };

    tailnetDomain = lib.mkOption {
      type = lib.types.str;
      description = "Tailscale DNS domain.";
    };

    exclude = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [];
      description = "Tailscale service names excluded from monitoring.";
    };

    overrides = lib.mkOption {
      type = lib.types.attrsOf (lib.types.submodule {
        options = {
          path = lib.mkOption {
            type = lib.types.str;
            default = "/";
          };

          interval = lib.mkOption {
            type = lib.types.str;
            default = "60s";
          };

          statusConditions = lib.mkOption {
            type = lib.types.listOf lib.types.str;
            default = [
              "[STATUS] >= 200"
              "[STATUS] < 400"
            ];
          };
        };
      });

      default = {};
      description = "Monitoring overrides per Tailscale service.";
    };
  };

  config = lib.mkIf
    (config.services.gatus.enable && cfg.enable)
    {
      services.gatus.settings.endpoints =
        lib.concatMap getEndpoints cfg.hosts;
    };
}

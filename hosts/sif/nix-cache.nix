{ config, ... }:

{
  imports = [
    ../../modules/services/nix-binary-cache.nix
  ];

  my.nixBinaryCache = {
    enable = true;
    mountPoint = "/srv/nix-cache";
    port = 8091;
  };

  # Expose the binary cache through Tailscale Services.
  my.tailscaleServices.local.nix-cache = {
    enable = true;
    serviceName = "nix-cache";
    inherit (config.my.nixBinaryCache) port;
    systemdUnit = "nginx.service";
  };
}

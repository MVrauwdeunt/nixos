{ config, ... }:

{
  imports = [
    ../../modules/tailscale-services.nix
  ];

  my.tailscale.tags = [ "nixos" ];

  systemd.services.tailscale-services = {
    after = [ "tailscaled-autoconnect.service" ];
    wants = [ "tailscaled-autoconnect.service" ];
  };

  my.tailscaleServices.local.sunshine = {
    enable = config.services.sunshine.enable;
    serviceName = "sunshine";
    port = 47990;
    scheme = "https+insecure";
    systemdUnit = null;
  };
}

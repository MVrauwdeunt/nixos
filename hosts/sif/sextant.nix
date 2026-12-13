{ inputs, ... }:

{
  imports = [
    inputs.sextant.nixosModules.default
  ];

  services.sextant = {
    enable = true;
    addr = "127.0.0.1:8092";
    publicUrl = "https://sextant.fiordland-gar.ts.net";

    # Disable fleet mutations during initial integration.
    write = false;
    gate = "none";
    allowUnvalidated = false;

    database.createLocally = true;
    secureCookies = true;
  };

  # Expose Sextant through the existing Tailscale Services manager.
  my.tailscaleServices.local.sextant = {
    enable = true;
    serviceName = "sextant";
    port = 8092;
    systemdUnit = "sextant.service";
  };
}

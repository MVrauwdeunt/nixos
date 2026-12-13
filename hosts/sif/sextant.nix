{ inputs, ... }:

{
  imports = [
    inputs.sextant.nixosModules.default
  ];

  services.sextant = {
    enable = true;
    addr = "127.0.0.1:8092";

    # Disable fleet mutations during initial integration.
    write = false;
    gate = "none";
    allowUnvalidated = false;

    database.createLocally = true;
    secureCookies = true;
  };
}

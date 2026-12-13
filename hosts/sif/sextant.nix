{ config, inputs, ... }:

{
  imports = [
    inputs.sextant.nixosModules.default
  ];

  sops.secrets."sextant/environment" = {
    sopsFile = ./sextant-secrets.yaml;
    key = "environment";
    owner = "root";
    group = "root";
    mode = "0400";
    restartUnits = [ "sextant.service" ];
  };

  sops.secrets."sextant/netrc" = {
    sopsFile = ./sextant-secrets.yaml;
    key = "netrc";
    owner = "root";
    group = "root";
    mode = "0400";
    restartUnits = [ "sextant.service" ];
  };

  services.sextant = {
    repo = "/var/lib/sextant/asgard";

    gitRemote = {
      url = "https://forgejo.fiordland-gar.ts.net/zanbee/nixos.git";
      branch = "main";
      netrcFile = config.sops.secrets."sextant/netrc".path;
    };

    enable = true;
    addr = "127.0.0.1:8092";
    publicUrl = "https://sextant.fiordland-gar.ts.net";

    # Keep fleet mutations disabled until the gate is ready.
    write = false;
    gate = "remote";
    gateUrl = "http://127.0.0.1:8093";
    extraArgs = [ "--release-cache" ];
    allowUnvalidated = false;

    database.createLocally = true;
    secureCookies = true;

    oidc = {
      issuer = "https://auth.gladsheimr.nl";
      clientId = "sextant";
      groupsClaim = "groups";

      scopes = [
        "openid"
        "profile"
        "email"
        "groups"
      ];
    };

    ownerGroups = [ "admins" ];

    environmentFile =
      config.sops.secrets."sextant/environment".path;
  };

  my.tailscaleServices.local.sextant = {
    enable = true;
    serviceName = "sextant";
    port = 8092;
    systemdUnit = "sextant.service";
  };
}

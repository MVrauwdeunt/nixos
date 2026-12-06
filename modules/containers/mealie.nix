
{ config, lib, ... }:

let
  cfg = config.apps.mealie;
in
{
  imports = [
    (import ./common.nix {
      name = "mealie";

      image = "ghcr.io/mealie-recipes/mealie:v3.32.0@sha256:fcf6e2da559d9cc5f8409218c735a5d95d41ba3dfb1796013807acea8258a112";

      port = 9000;
      bindAddress = "127.0.0.1";
      configMount = "/app/data";

      tailscaleDefault = true;

      # Behoud de oorspronkelijke Podman-instellingen.
      bridgeNetwork = false;
      disableHealthcheck = false;

      environment = {
        ALLOW_SIGNUP = "false";
        BASE_URL = "https://mealie.gladsheimr.nl";
      };
    })
  ];

  config = lib.mkIf cfg.enable {
    sops.secrets."saga/mealie_openai_api_key" = {};

    sops.templates."mealie.env".content = ''
      OPENAI_API_KEY=${config.sops.placeholder."saga/mealie_openai_api_key"}
    '';

    virtualisation.oci-containers.containers.mealie.environmentFiles = [
      config.sops.templates."mealie.env".path
    ];
  };
}

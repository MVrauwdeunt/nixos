{ config, lib, ... }:

{
  imports = [
    (import ./common.nix {
      name = "arr-dashboard";
      image = "docker.io/khak1s/arr-dashboard:2.25.3@sha256:df7f1a5ce62a32944f5fc7e93d04c6b828ab317d196634f42204f6674ba77341";
      port = 3000;
      tailscaleDefault = true;
      networks = [ "arr-internal" ];

      bindAddress = "0.0.0.0";
    })
  ];

  options.apps.arr-dashboard.tailscale.serviceName = lib.mkOption {
    type = lib.types.str;
    default = "arr-dashboard";
    description = "Tailscale service name.";
  };

  config = lib.mkIf config.apps.arr-dashboard.enable (
    let
      publicHost = "${config.apps.arr-dashboard.tailscale.serviceName}.fiordland-gar.ts.net";
      publicUrl = "https://${publicHost}";
    in
    {
      virtualisation.oci-containers.containers.arr-dashboard.environment = {
        APP_URL = publicUrl;
        API_CORS_ORIGIN = publicUrl;
        WEBAUTHN_RP_NAME = "Arr Dashboard";
        WEBAUTHN_RP_ID = publicHost;
        WEBAUTHN_ORIGIN = publicUrl;
      };
    }
  );
}

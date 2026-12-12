{ config, lib, ... }:

{
  imports = [
    (import ./common.nix {
      name = "arr-dashboard";
      image = "docker.io/khak1s/arr-dashboard:2.25.4@sha256:db55693b759bfbb7888f0cdff398d2335499be4584594612668167d97f8ec44f";
      port = 3000;
      tailscaleDefault = true;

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

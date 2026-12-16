{ ... }:

{
  imports = [
    (import ./common.nix {
      name = "seerr";
      image = "ghcr.io/seerr-team/seerr:v3.5.2@sha256:aadee014b40e28cf9aa4928bc9d1183a6eb08f8c44d543cddc9efdcb16549be2";
      port = 5055;
      tailscaleDefault = true;
      networks = [ "arr-internal" ];

      bindAddress = "0.0.0.0";
      configMount = "/app/config";
      usePuidPgid = false;
      environment.PORT = "5055";
    })
  ];
}

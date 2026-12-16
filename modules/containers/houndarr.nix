{ ... }:

{
  imports = [
    (import ./common.nix {
      name = "houndarr";
      image = "ghcr.io/av1155/houndarr:v1.13.4@sha256:94d89682412a6ad24fdd3adfdbfd7665bba621b583d467b84d2d6e3577bb5f6f";
      port = 8877;
      configMount = "/data";
      tailscaleDefault = true;
      networks = [ "arr-internal" ];

      directoryMode = "0700";
      disableHealthcheck = false;
    })
  ];
}

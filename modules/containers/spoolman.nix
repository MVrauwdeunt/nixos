{ ... }:

{
  imports = [
    (import ./common.nix {
      name = "spoolman";
      image = "ghcr.io/donkie/spoolman:0.27.1@sha256:1ebb4f6a62c2e72a07f18b07ebfdbd96322f5bc2eb72570af3088f68d7c393b1";
      port = 7912;
      containerPort = 8000;
      configMount = "/home/app/.local/share/spoolman";
      tailscaleDefault = true;
      directoryOwner = "-";
      directoryGroup = "-";
      usePuidPgid = false;
      bridgeNetwork = false;
      disableHealthcheck = false;
    })
  ];
}

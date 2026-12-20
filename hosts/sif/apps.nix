{ lib, ... }:

let
  enabledApps = [
    "beszel"
    "overlook"
    "forgejo"
    "netalertx"
    "unifi-os-server"
    "unifi-mcp"
    "n8n"
    "garmin-bridge"
    "homelable"
    "dependency-track"
    "homebox"
  ];

  appModules =
    map (name: ../../modules/containers/${name}.nix) enabledApps;
in
{
  imports = appModules ++ [ ../../modules/containers/unifi.nix ];

  apps =
    (lib.genAttrs enabledApps (_: {
      enable = true;
      openFirewall = false;
    }))
    // {
      unifi-mcp = {
        enable = true;
        openFirewall = false;
        tailscale.enable = false;
        listenAddress = "100.108.247.120";
      };

      unifi.enable = false;

      unifi-os-server = {
        enable = true;
        openFirewall = false;
        informHost = "192.168.100.150";
        port = 8443;
      };

      homelable = {
        enable = true;
        openFirewall = false;

        mcp = {
          enable = true;
          port = 8001;
          listenAddress = "0.0.0.0";
          openFirewall = true;
        };
      };
    };
}
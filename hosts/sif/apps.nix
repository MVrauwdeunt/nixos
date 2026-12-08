{ lib, ... }:

let
  enabledApps = [
    "beszel"
    "overlook"
    "parse-dmarc"
    "forgejo"
    "netalertx"
    "unifi"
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
  imports = appModules;

  apps =
    (lib.genAttrs enabledApps (_: {
      enable = true;
      openFirewall = false;
    }))
    // {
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
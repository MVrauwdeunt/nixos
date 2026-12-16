{ ... }:

{
  imports = [
    ../../modules/tailscale-services.nix
  ];

  my.tailscale.tags = [
    "server"
    "nixos"
  ];

  apps.beszel-agent.enable = true;

  apps.hyperion.tailscale.enable = true;
}

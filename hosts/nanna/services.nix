{ ... }:

{
  imports = [
    ../../modules/tailscale-services.nix
  ];

  my.tailscale.tags = [ "nixos" ];

  apps.beszel-agent.enable = true;

  apps.hyperion.tailscale.enable = true;
}

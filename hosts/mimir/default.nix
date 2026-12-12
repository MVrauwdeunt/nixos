
{ modulesPath, ... }:
{
  imports = [
    (modulesPath + "/virtualisation/proxmox-lxc.nix")
    ../../modules/roles/proxmox-lxc.nix

    ../../modules/users/zanbee
    ../../modules/podman-networks.nix
    ../../modules/tailscale-services.nix
    ../../modules/services/comin.nix

    ./system.nix
    ./networking.nix
    ./sops.nix
    ./apps.nix
  ];

  my.cd.comin.enable = true;

  # End-to-end CD deployment test.
  environment.etc."asgard-release".text = "CD pilot 001";

  infrastructure.podman.networks.arr-internal = true;

  # apps.beszel-agent.enable = true;
}

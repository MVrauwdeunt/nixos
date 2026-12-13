{ modulesPath, ... }:

{
  imports = [
    (modulesPath + "/virtualisation/proxmox-lxc.nix")
    ../../modules/roles/proxmox-lxc.nix
    ../../modules/users/zanbee

    ./system.nix
    ./sextant.nix
    ./sextant-gate-broker.nix
    ./networking.nix
    ./sops.nix
    ../../modules/tailscale-services.nix
    ../../modules/services/sbom-importer.nix
    ./apps.nix
    ./nix-cache.nix
    ./cache-upload.nix
  ];

  services.sbom-importer = {
    enable = true;
    interval = "15min";
    timer.enable = true;
  };

  # apps.beszel-agent.enable = true;
}
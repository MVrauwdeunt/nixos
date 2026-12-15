{ modulesPath, ... }:

{
  imports = [
    (modulesPath + "/virtualisation/proxmox-lxc.nix")
    ../../modules/roles/proxmox-lxc.nix
    ../../modules/users/zanbee

    ./system.nix
    ./networking.nix
    ./sops.nix
    ../../modules/tailscale-services.nix
    ../../modules/services/sbom-importer.nix
    ../../modules/services/gatus.nix
    ./apps.nix
    ./nix-cache.nix
    ./cache-upload.nix
  ];

  services.sbom-importer = {
    enable = true;
    interval = "15min";
    timer.enable = true;
  };

  services.gatus = {
    enable = true;
    tailscale.enable = true;

    settings.endpoints = [
      {
        name = "Forgejo";
        group = "Infrastructure";
        url = "https://forgejo.fiordland-gar.ts.net/api/v1/version";
        interval = "60s";

        conditions = [
          "[STATUS] == 200"
          "[CERTIFICATE_EXPIRATION] > 168h"
        ];
      }
    ];
  };

  # apps.beszel-agent.enable = true;
}

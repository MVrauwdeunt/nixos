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
    ../../modules/services/gatus-inventory.nix
    ./apps.nix
    ./overlook.nix
    ./overlook-integrations.nix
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

    inventory = {
      enable = true;

      tailnetDomain = "fiordland-gar.ts.net";

      hosts = [
        "sif"
        "saga"
        "mimir"
        "vili"
        "vidar"
      ];

      exclude = [];

      overrides = {
        sunshine.statusConditions = [
          "[STATUS] == any(200, 302, 401)"
        ];
        forgejo.path = "/api/v1/version";
        jellyfin.path = "/health";
        photos.path = "/api/server/ping";
        nix-cache.path = "/nix-cache-info";

        adventurelog.path = "/health";
        adventureapi.path = "/health/";

        hermes.statusConditions = [
          "[STATUS] == any(200, 302, 401)"
        ];
      };
    };
  };

  apps.beszel-agent.enable = true;

  # Allow the local Beszel Hub to monitor Sif.
  networking.firewall.interfaces.podman0.allowedTCPPorts = [ 45876 ];
}

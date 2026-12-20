{ config, lib, pkgs, ... }:

{
  apps.overlook.mcp.enable = true;

  apps.overlook.extraSources = {
    gatus = [
      {
        url = "https://gatus.fiordland-gar.ts.net";
        threshold = 3;

        areas = {
          SIF = "network";
          SAGA = "apps";
          MIMIR = "apps";
          VILI = "apps";
          BIFROST = "network";
          RATATOSK = "network";
        };
      }
    ];

    proxmox = [
      {
        name = "Hvergelmir";
        url = "https://hvergelmir:8006";
        token = "overlook@pve!overlook";
        secret = "\${PROXMOX_SECRET}";
        ca = "/etc/overlook/pve-root-ca.pem";
      }
    ];
  };

  sops.secrets."sif/overlook-proxmox-secret" = {
    sopsFile = ../../secrets.yaml;
    restartUnits = [ "podman-overlook.service" ];
  };

  sops.templates."overlook.env" = {
    mode = "0400";

    content = ''
      PROXMOX_SECRET=${config.sops.placeholder."sif/overlook-proxmox-secret"}
    '';
  };

  virtualisation.oci-containers.containers.overlook = {
    environmentFiles = [
      config.sops.templates."overlook.env".path
    ];
  };

  systemd.services.podman-overlook = {
    restartTriggers = [ ./pve-root-ca.pem ];

    # Install the CA certificate before starting the container.
    preStart = lib.mkAfter ''
      ${pkgs.coreutils}/bin/install -m 0644 \
        ${./pve-root-ca.pem} \
        "${config.apps.overlook.dataDir}/pve-root-ca.pem"
    '';
  };
}

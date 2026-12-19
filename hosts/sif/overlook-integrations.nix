{ config, ... }:

let
  domain = "fiordland-gar.ts.net";
in
{
  sops.secrets."sif/overlook-env" = {
    restartUnits = [ "podman-overlook.service" ];
  };

  virtualisation.oci-containers.containers.overlook.environmentFiles = [
    config.sops.secrets."sif/overlook-env".path
  ];

  apps.overlook.extraSources = {
    forgejo = [{
      url = "https://forgejo.${domain}";
      repos = [ "zanbee/nixos" ];
      token = "\${OVERLOOK_FORGEJO_TOKEN}";
    }];

    pihole = [{
      url = "http://syn.${domain}";
      password = "\${OVERLOOK_PIHOLE_PASSWORD}";
    }];

    homeassistant = [{
      url = "http://192.168.178.12:8123";
      token = "\${OVERLOOK_HA_TOKEN}";
    }];

    nextcloud = [{
      url = "https://cloud.openmailbox.nl";
      token = "\${OVERLOOK_NEXTCLOUD_TOKEN}";
    }];

    immich = [{
      url = "https://photos.${domain}";
      key = "\${OVERLOOK_IMMICH_KEY}";
    }];

    paperless = [{
      url = "https://paperless.${domain}";
      token = "\${OVERLOOK_PAPERLESS_TOKEN}";
    }];

    jellyfin = [{
      url = "https://jellyfin.${domain}";
      key = "\${OVERLOOK_JELLYFIN_KEY}";
    }];

    radarr = [{
      url = "https://radarr.${domain}";
      key = "\${OVERLOOK_RADARR_KEY}";
    }];

    sonarr = [{
      url = "https://sonarr.${domain}";
      key = "\${OVERLOOK_SONARR_KEY}";
    }];

    prowlarr = [{
      url = "https://prowlarr.${domain}";
      key = "\${OVERLOOK_PROWLARR_KEY}";
    }];

    seerr = [{
      url = "https://seerr.${domain}";
      key = "\${OVERLOOK_SEERR_KEY}";
    }];

    unifi = [{
      url = "https://unifi.${domain}";
      key = "\${OVERLOOK_UNIFI_KEY}";
    }];
  };
}

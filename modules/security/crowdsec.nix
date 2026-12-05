{ config, lib, ... }:

let
  cfg = config.asgard.security.crowdsec;
in
{
  options.asgard.security.crowdsec = {
    enable = lib.mkEnableOption "CrowdSec protection";

    firewallBouncer = lib.mkEnableOption
      "CrowdSec firewall remediation";

    extraCollections = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [];
      description = "Additional host-specific CrowdSec collections.";
    };

    extraAcquisitions = lib.mkOption {
      type = lib.types.listOf lib.types.attrs;
      default = [];
      description = "Additional host-specific log acquisitions.";
    };

    extraGroups = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [];
      description = "Additional groups for log file access.";
    };
  };

  config = lib.mkIf cfg.enable {
    services.crowdsec = {
      enable = true;
      openFirewall = false;
      autoUpdateService = true;

      settings = {
        lapi.credentialsFile =
          "/var/lib/crowdsec/state/local_api_credentials.yaml";

        general.api.server = {
          enable = true;
          listen_uri = "127.0.0.1:8080";
        };
      };

      hub.collections = lib.unique ([
        "crowdsecurity/linux"
        "crowdsecurity/sshd"
      ] ++ cfg.extraCollections);

      localConfig.acquisitions = [
        {
          source = "journalctl";
          journalctl_filter = [
            "_SYSTEMD_UNIT=sshd.service"
          ];
          labels.type = "syslog";
        }
      ] ++ cfg.extraAcquisitions;
    };

    systemd.services.crowdsec.serviceConfig.SupplementaryGroups =
      cfg.extraGroups;

    services.crowdsec-firewall-bouncer = {
      enable = cfg.firewallBouncer;
      registerBouncer.enable = cfg.firewallBouncer;
    };
  };
}

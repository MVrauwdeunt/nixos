{ ... }:

let
  # Shared Nextcloud background service hardening
  nextcloudHardening = {
    NoNewPrivileges = true;
    CapabilityBoundingSet = "";
    ProtectSystem = "strict";
    ReadWritePaths = [
      "/var/lib/nextcloud"
      "/tmp"
      "/var/tmp"
    ];
    ProtectHome = true;
    PrivateDevices = true;
    ProtectKernelTunables = true;
    ProtectKernelModules = true;
    ProtectKernelLogs = true;
    ProtectControlGroups = true;
    RestrictNamespaces = true;
    RestrictSUIDSGID = true;
    ProtectClock = true;
    LockPersonality = true;
  };
in
{
  imports = [
    ../../modules/security/crowdsec.nix
    ../../modules/security/acme-dane.nix
  ];

  # Kernel hardening
  boot.kernel.sysctl = {
    "kernel.kptr_restrict" = 2;
    "fs.suid_dumpable" = 0;
    "fs.protected_fifos" = 2;
    "fs.protected_regular" = 2;
    "dev.tty.ldisc_autoload" = 0;
  };

  # Prevent sensitive process memory from being stored after crashes
  systemd.coredump.settings.Coredump = {
    Storage = "none";
    ProcessSizeMax = 0;
  };

  # Automx2 service isolation
  systemd.services.automx2.serviceConfig = {
    NoNewPrivileges = true;
    CapabilityBoundingSet = "";
    ProtectSystem = "strict";
    ProtectHome = true;
    PrivateTmp = true;
    PrivateDevices = true;
    ProtectKernelTunables = true;
    ProtectKernelModules = true;
    ProtectKernelLogs = true;
    ProtectControlGroups = true;
    RestrictNamespaces = true;
    RestrictSUIDSGID = true;
    ProtectClock = true;
    LockPersonality = true;
  };

  # Nextcloud background service isolation
  systemd.services.nextcloud-cron.serviceConfig = nextcloudHardening;

  systemd.services.nextcloud-update-db = {
    # Ensure ExecCondition uses the correct configuration directory
    environment.NEXTCLOUD_CONFIG_DIR = "/var/lib/nextcloud/config";
    serviceConfig = nextcloudHardening;
  };

  # Postfix service isolation
  systemd.services.postfix.serviceConfig = {
    ProtectClock = true;
    ProtectKernelLogs = true;
    LockPersonality = true;
    SystemCallArchitectures = "native";
  };

  # CrowdSec intrusion detection and firewall remediation
  asgard.security.crowdsec = {
    enable = true;
    firewallBouncer = true;
    publicInterfaces = [ "ens3" ];

    extraCollections = [
      "crowdsecurity/postfix"
      "crowdsecurity/dovecot"
      "crowdsecurity/nginx"
    ];

    extraGroups = [
      "nginx"
    ];

    extraAcquisitions = [
      {
        source = "journalctl";
        journalctl_filter = [
          "_SYSTEMD_UNIT=postfix.service"
        ];
        labels.type = "syslog";
      }
      {
        source = "journalctl";
        journalctl_filter = [
          "_SYSTEMD_UNIT=dovecot.service"
        ];
        labels.type = "syslog";
      }
      {
        source = "file";
        filenames = [
          "/var/log/nginx/access.log"
          "/var/log/nginx/error.log"
        ];
        labels.type = "nginx";
      }
    ];
  };

  # ACME and DANE certificate management
  asgard.security.acmeDane = {
    enable = true;
    domain = "ratatosk.openmailbox.nl";
  };
}

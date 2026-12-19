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
    ./automx2-apparmor.nix
    ./nginx-apparmor.nix
    ./rspamd-apparmor.nix
    ./nextcloud-apparmor.nix
    ./nextcloud-cron-apparmor.nix
    ./nextcloud-update-db-apparmor.nix
    ./dovecot-apparmor.nix
    ./postfix-apparmor.nix
    ../../modules/security/crowdsec.nix
    ../../modules/security/acme-dane.nix
  ];

  # Mandatory access control
  security.apparmor.enable = true;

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

  # Linux kernel security auditing
  security.audit = {
    enable = true;
    backlogLimit = 8192;
    failureMode = "printk";

    rules = [
      # Privileged program execution
      "-a always,exit -F arch=b64 -S execve,execveat -F euid=0 -F uid!=0 -k privilege_escalation"

      # Account and privilege modifications
      "-a always,exit -F arch=b64 -F path=/etc/passwd -F perm=wa -k identity_changes"
      "-a always,exit -F arch=b64 -F path=/etc/shadow -F perm=wa -k identity_changes"
      "-a always,exit -F arch=b64 -F path=/etc/group -F perm=wa -k identity_changes"
      "-a always,exit -F arch=b64 -F path=/etc/sudoers -F perm=wa -k identity_changes"

      # Kernel module modifications
      "-a always,exit -F arch=b64 -S init_module,finit_module,delete_module -k kernel_modules"
    ];
  };

  # Persistent security audit logging
  security.auditd = {
    enable = true;

    settings = {
      log_file = "/var/log/audit/audit.log";
      max_log_file = 50;
      num_logs = 5;
      max_log_file_action = "rotate";

      space_left = 1024;
      space_left_action = "syslog";

      admin_space_left = 512;
      admin_space_left_action = "suspend";

      disk_full_action = "suspend";
      disk_error_action = "syslog";
    };
  };

  # CrowdSec intrusion detection and firewall remediation
  asgard.security.crowdsec = {
    enable = true;
    firewallBouncer = true;
    # Use the primary interface name for IPv4 and IPv6 firewall rules.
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
    prepareRolloverKey = true;
  };
}

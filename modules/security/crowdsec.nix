{ config, lib, pkgs, ... }:

let
  cfg = config.asgard.security.crowdsec;
  crowdsec = config.services.crowdsec;

  bouncerName = "asgard-firewall-bouncer";
  bouncerStateDir = "/var/lib/asgard-crowdsec-bouncer";
  apiKeyFile = "${bouncerStateDir}/api-key.cred";

  # Generate the same configuration as the upstream CrowdSec module.
  configFile = (pkgs.formats.yaml { }).generate
    "crowdsec.yaml" crowdsec.settings.general;

  cscli = "${lib.getExe' crowdsec.package "cscli"} -c ${configFile}";
in
{
  options.asgard.security.crowdsec = {
    enable = lib.mkEnableOption "CrowdSec protection";

    firewallBouncer = lib.mkEnableOption
      "CrowdSec firewall remediation";

    publicInterfaces = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [];
      description = "Public interfaces subject to CrowdSec remediation.";
    };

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

    # Disable the broken upstream automatic registration.
    services.crowdsec-firewall-bouncer = {
      enable = cfg.firewallBouncer;
      registerBouncer.enable = false;

      secrets.apiKeyPath = lib.mkIf cfg.firewallBouncer apiKeyFile;

      settings.iptables_chains =
        lib.mkIf (cfg.publicInterfaces != []) [
          "ASGARD_CROWDSEC"
        ];
    };

    # Restrict CrowdSec remediation to public interfaces.
    networking.firewall = lib.mkIf
      (cfg.firewallBouncer && cfg.publicInterfaces != []) {
        extraCommands = ''
          for fw in iptables ip6tables; do
            $fw -w -N ASGARD_CROWDSEC 2>/dev/null || true

            ${lib.concatMapStringsSep "\n" (iface: ''
              while $fw -w -C INPUT -i ${lib.escapeShellArg iface} -j ASGARD_CROWDSEC 2>/dev/null; do
                $fw -w -D INPUT -i ${lib.escapeShellArg iface} -j ASGARD_CROWDSEC
              done

              $fw -w -I INPUT 1 -i ${lib.escapeShellArg iface} -j ASGARD_CROWDSEC
            '') cfg.publicInterfaces}
          done
        '';

        extraStopCommands = ''
          for fw in iptables ip6tables; do
            ${lib.concatMapStringsSep "\n" (iface: ''
              while $fw -w -C INPUT -i ${lib.escapeShellArg iface} -j ASGARD_CROWDSEC 2>/dev/null; do
                $fw -w -D INPUT -i ${lib.escapeShellArg iface} -j ASGARD_CROWDSEC
              done
            '') cfg.publicInterfaces}
          done
        '';
      };

    assertions = [
      {
        assertion =
          !(cfg.firewallBouncer && cfg.publicInterfaces != [])
          || !config.networking.nftables.enable;
        message = "CrowdSec publicInterfaces currently requires iptables.";
      }
    ];

    # Register the bouncer without modifying CrowdSec's state directory.
    systemd.services.asgard-crowdsec-bouncer-register =
      lib.mkIf cfg.firewallBouncer {
        description = "Register Asgard CrowdSec Firewall Bouncer";

        after = [ "crowdsec.service" ];
        requires = [ "crowdsec.service" ];
        before = [ "crowdsec-firewall-bouncer.service" ];

        path = [
          pkgs.coreutils
          pkgs.jq
        ];

        serviceConfig = {
          Type = "oneshot";
          User = crowdsec.user;
          Group = crowdsec.group;

          DynamicUser = false;
          StateDirectory = "asgard-crowdsec-bouncer";
          StateDirectoryMode = "0700";
          UMask = "0077";

          NoNewPrivileges = true;
          PrivateTmp = true;
          PrivateDevices = true;
          ProtectHome = true;
          ProtectSystem = "strict";

          ReadWritePaths = [
            "/var/lib/crowdsec"
            bouncerStateDir
          ];
        };

        script = ''
          set -euo pipefail

          # Check registration without exposing credentials.
          registrations="$(${cscli} bouncers list --output json)"

          if printf '%s\n' "$registrations" |
            jq -e 'any(.[]; .name == "${bouncerName}")' >/dev/null
          then
            if [ -s "${apiKeyFile}" ]; then
              echo "Bouncer already registered."
              exit 0
            fi

            echo "Bouncer registered but API key is missing."
            exit 1
          fi

          # Generate and store the API key atomically.
          tmp="$(mktemp "${bouncerStateDir}/api-key.XXXXXX")"
          trap 'rm -f "$tmp"' EXIT

          ${cscli} bouncers add \
            --output raw -- "${bouncerName}" > "$tmp"

          test -s "$tmp"
          chmod 0600 "$tmp"
          mv -f "$tmp" "${apiKeyFile}"

          echo "Bouncer registration completed."
        '';
      };

    systemd.services.crowdsec-firewall-bouncer =
      lib.mkIf cfg.firewallBouncer {
        after = [
          "asgard-crowdsec-bouncer-register.service"
        ];

        requires = [
          "asgard-crowdsec-bouncer-register.service"
        ];
      };
  };
}

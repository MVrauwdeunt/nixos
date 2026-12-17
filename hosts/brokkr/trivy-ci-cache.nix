{ pkgs, ... }:

{
  systemd.tmpfiles.rules = [
    "d /var/lib/trivy-ci-cache 0755 root root -"
  ];

  systemd.services.trivy-ci-cache-refresh = {
    description = "Refresh trusted Trivy CI database snapshot";

    wants = [
      "network-online.target"
      "tailscaled.service"
      "dnsmasq.service"
    ];

    after = [
      "network-online.target"
      "tailscaled.service"
      "dnsmasq.service"
    ];

    path = with pkgs; [
      trivy
      coreutils
      findutils
      gnused
      gawk
      jq
      util-linux
    ];

    environment = {
      HOME = "/var/lib/trivy-ci-cache";
      TRIVY_EXPECTED_VERSION = "Version: ${pkgs.trivy.version}";
    };

    script = builtins.readFile ./refresh-trivy-cache.sh;

    serviceConfig = {
      Type = "oneshot";
      User = "root";
      Group = "root";

      StateDirectory = "trivy-ci-cache";
      StateDirectoryMode = "0755";

      TimeoutStartSec = "40min";
      Nice = 10;
      UMask = "0022";

      NoNewPrivileges = true;
      PrivateTmp = true;
      ProtectHome = true;
      ProtectSystem = "strict";
    };
  };

  systemd.timers.trivy-ci-cache-refresh = {
    description = "Periodically refresh Trivy CI databases";

    wantedBy = [ "timers.target" ];

    timerConfig = {
      OnCalendar = "*-*-* 01/2:05:00";
      Persistent = true;
      RandomizedDelaySec = "5min";
    };
  };
}

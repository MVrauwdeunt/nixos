{ config, pkgs, ... }:

let
  package = pkgs.callPackage ../../pkgs/dmarc-report-viewer {};
  port = 18082;

  passwordFile =
    config.sops.secrets."sif/parse-dmarc/imap-password".path;
in
{
  sops.secrets."sif/parse-dmarc/imap-password".restartUnits = [
    "dmarc-report-viewer.service"
  ];

  systemd.services.dmarc-report-viewer = {
    description = "DMARC and SMTP TLS Report Viewer";

    wantedBy = [ "multi-user.target" ];

    after = [
      "network-online.target"
      "dovecot.service"
    ];

    wants = [ "network-online.target" ];

    environment = {
      IMAP_HOST = "ratatosk.openmailbox.nl";
      IMAP_PORT = "993";
      IMAP_USER = "reports@openmailbox.nl";
      IMAP_FOLDER = "INBOX";
      IMAP_FOLDER_DEPTH = "2";

      HTTP_SERVER_BINDING = "127.0.0.1";
      HTTP_SERVER_PORT = toString port;

      # Access is controlled by Tailscale grants.
      HTTP_SERVER_PASSWORD = "";

      SSL_CERT_FILE = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
    };

    script = ''
      export IMAP_PASSWORD="$(${pkgs.coreutils}/bin/cat "$CREDENTIALS_DIRECTORY/imap-password")"

      exec ${package}/bin/dmarc-report-viewer
    '';

    serviceConfig = {
      Type = "simple";
      DynamicUser = true;

      LoadCredential = [
        "imap-password:${passwordFile}"
      ];

      Restart = "on-failure";
      RestartSec = 10;

      # Service hardening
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
      ProtectClock = true;
      RestrictNamespaces = true;
      RestrictSUIDSGID = true;
      LockPersonality = true;
      SystemCallArchitectures = "native";
    };
  };

  my.tailscaleServices.local.dmarc = {
    enable = true;
    serviceName = "dmarc";
    inherit port;
    scheme = "http";
    systemdUnit = "dmarc-report-viewer.service";
  };
}

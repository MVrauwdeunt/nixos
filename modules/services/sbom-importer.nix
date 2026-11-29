{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.services.sbom-importer;
in
{
  options.services.sbom-importer = {
    enable = lib.mkEnableOption "Dependency-Track SBOM importer";

    interval = lib.mkOption {
      type = lib.types.str;
      default = "15min";
      description = "Interval between SBOM import runs.";
    };

    timer.enable = lib.mkOption {
      type = lib.types.bool;
      default = true;
      description = "Enable periodic SBOM imports.";
    };
  };

  config = lib.mkIf cfg.enable {
    sops.secrets = {
      "sif/sbom_importer_forgejo_token" = {
        owner = "root";
        mode = "0400";
      };

      "sif/sbom_importer_dependency_track_api_key" = {
        owner = "root";
        mode = "0400";
      };
    };

    systemd.services.sbom-importer = {
      description = "Forgejo to Dependency-Track SBOM importer";

      wants = [
        "network-online.target"
      ];

      after = [
        "network-online.target"
        "tailscaled.service"
        "podman-forgejo.service"
        "podman-dependency-track-api.service"
        "sops-nix.service"
      ];

      serviceConfig = {
        Type = "oneshot";

        ExecStart = "${pkgs.python3}/bin/python3 ${./sbom-importer.py}";

        LoadCredential = [
          "forgejo-token:${config.sops.secrets."sif/sbom_importer_forgejo_token".path}"
          "dependency-track-api-key:${config.sops.secrets."sif/sbom_importer_dependency_track_api_key".path}"
        ];

        # Persistent importer state.
        DynamicUser = true;
        StateDirectory = "sbom-importer";
        StateDirectoryMode = "0700";
        UMask = "0077";

        # Filesystem isolation.
        ProtectSystem = "strict";
        ProtectHome = true;
        PrivateTmp = true;
        PrivateDevices = true;

        # Privilege isolation.
        NoNewPrivileges = true;
        CapabilityBoundingSet = "";
        AmbientCapabilities = "";
        RestrictSUIDSGID = true;
        RestrictRealtime = true;
        RestrictNamespaces = true;
        LockPersonality = true;

        # Kernel protection.
        ProtectKernelTunables = true;
        ProtectKernelModules = true;
        ProtectKernelLogs = true;
        ProtectControlGroups = true;
        ProtectClock = true;
        ProtectHostname = true;

        # Restrict available socket families.
        RestrictAddressFamilies = [
          "AF_UNIX"
          "AF_INET"
          "AF_INET6"
        ];

        SystemCallArchitectures = "native";

        # Resource limits.
        MemoryMax = "1G";
        TasksMax = 32;
        CPUQuota = "100%";
        TimeoutStartSec = "60min";

        StandardOutput = "journal";
        StandardError = "journal";
      };

      environment = {
        PYTHONUNBUFFERED = "1";
        PYTHONDONTWRITEBYTECODE = "1";
        SSL_CERT_FILE = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
      };
    };

    systemd.timers.sbom-importer = lib.mkIf cfg.timer.enable {
      description = "Periodic Dependency-Track SBOM import";

      wantedBy = [ "timers.target" ];

      timerConfig = {
        OnBootSec = "5min";
        OnUnitInactiveSec = cfg.interval;
        AccuracySec = "1min";
        Unit = "sbom-importer.service";
      };
    };
  };
}

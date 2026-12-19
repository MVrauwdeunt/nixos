{ config, lib, ... }:

let
  cfg = config.apps.unifi-os-server;

  persistentMounts = {
    persistent = "/persistent";
    var-log = "/var/log";
    data = "/data";
    srv = "/srv";
    etc-rabbitmq-ssl = "/etc/rabbitmq/ssl";
  };

  tcpPorts = [ 8080 6789 8444 8880 8881 8882 ];
  udpPorts = [ 3478 10001 5514 ];
in
{
  options.apps.unifi-os-server = {
    enable = lib.mkEnableOption "UniFi OS Server container";

    image = lib.mkOption {
      type = lib.types.str;
      default = "ghcr.io/lemker/unifi-os-server:latest@sha256:1c0c348bc71238a338c19c096723fdf8f1368fa28eb4aebadca6077551ff229d";
      description = "Digest-pinned UniFi OS Server image.";
    };

    dataDir = lib.mkOption {
      type = lib.types.str;
      default = "/var/lib/unifi-os-server";
    };

    informHost = lib.mkOption {
      type = lib.types.str;
      description = "Hostname or IP reachable by UniFi devices.";
    };

    port = lib.mkOption {
      type = lib.types.port;
      default = 11443;
    };

    memoryLimit = lib.mkOption {
      type = lib.types.str;
      default = "2g";
    };

    openFirewall = lib.mkOption {
      type = lib.types.bool;
      default = false;
    };

    tailscale = {
      enable = lib.mkOption {
        type = lib.types.bool;
        default = true;
      };

      serviceName = lib.mkOption {
        type = lib.types.str;
        default = "unifi";
      };

      scheme = lib.mkOption {
        type = lib.types.enum [ "https" "https+insecure" ];
        default = "https+insecure";
      };
    };
  };

  config = lib.mkIf cfg.enable {

    assertions = [
      {
        assertion = !(config.apps.unifi.enable or false);
        message = "Disable the legacy UniFi controller first.";
      }
      {
        assertion = cfg.dataDir !=
          (config.apps.unifi.dataDir or "/var/lib/unifi");
        message = "UniFi OS Server must use a separate data directory.";
      }
    ];

    virtualisation.oci-containers.backend = "podman";

    # Preserve permissions managed by internal services.
    systemd.tmpfiles.rules = [
      "d ${cfg.dataDir} 0700 root root - -"
    ] ++ lib.mapAttrsToList
      (name: _: "d ${cfg.dataDir}/${name} - - - - -")
      persistentMounts;

    virtualisation.oci-containers.containers.unifi-os-server = {
      inherit (cfg) image;
      pull = "missing";
      autoStart = true;

      environment = {
        UOS_SYSTEM_IP = cfg.informHost;
      };

      ports = [
        "${toString cfg.port}:443"
        "10001:10002/udp"
      ]
      ++ map
        (port: "${toString port}:${toString port}/tcp")
        tcpPorts
      ++ map
        (port: "${toString port}:${toString port}/udp")
        (lib.remove 10001 udpPorts);

      volumes = lib.mapAttrsToList
        (name: mount: "${cfg.dataDir}/${name}:${mount}")
        persistentMounts;

      # Settings verified on Sif's unprivileged LXC.
      extraOptions = [
        "--network=bridge"
        "--systemd=always"
        "--cgroupns=private"
        "--cap-add=NET_ADMIN"
        "--cap-add=NET_RAW"
        "--memory=${cfg.memoryLimit}"
        "--pids-limit=4096"
        "--tmpfs=/run:rw,exec"
        "--tmpfs=/tmp:rw,exec"
        "--tmpfs=/var/opt/unifi/tmp:size=64m"
        "--stop-timeout=60"
        "--health-cmd=curl -fsS http://127.0.0.1/api/ping"
        "--health-interval=60s"
        "--health-timeout=5s"
        "--health-retries=3"
        "--health-start-period=120s"
      ];
    };

    networking.firewall = lib.mkIf cfg.openFirewall {
      allowedTCPPorts = [ cfg.port ] ++ tcpPorts;
      allowedUDPPorts = udpPorts;
    };
  };
}

{ config, lib, ... }:
let cfg = config.apps.forgejo;
in {
  imports = [ (import ./common.nix {
    name = "forgejo";
    inherit (cfg) image;
    port = 3000;
    publishedPorts = [
      "127.0.0.1:${toString cfg.port}:${toString cfg.port}"
      "127.0.0.1:${toString cfg.sshPort}:${toString cfg.sshPort}"
    ];
    dataDir = "/var/lib/forgejo";
    configMount = "/data";
    directoryOwner = "root";
    directoryGroup = "root";
    tailscaleDefault = true;
    useTimezone = false;
    usePuidPgid = false;
    bridgeNetwork = false;
    disableHealthcheck = false;
    environment = {
      FORGEJO__server__ROOT_URL = cfg.appUrl;
      FORGEJO__server__START_SSH_SERVER = "true";
      FORGEJO__server__SSH_DOMAIN = cfg.sshDomain;
      FORGEJO__server__SSH_PORT = toString cfg.sshPort;
      FORGEJO__server__SSH_LISTEN_PORT = toString cfg.sshPort;
      FORGEJO__actions__ARTIFACT_RETENTION_DAYS = "30";
      FORGEJO__actions__LOG_RETENTION_DAYS = "30";
    };
    extraOptions = [ "--hostname=forgejo" "--userns=host" ];
  }) ];

  options.apps.forgejo = {
    image = lib.mkOption {
      type = lib.types.str;
      default = "codeberg.org/forgejo/forgejo:17.0.2@sha256:879f4f10a98e3e167b32cde5f7ae3af0163d50bfacf567559a27a0e95a95670c";
    };
    sshPort = lib.mkOption { type = lib.types.port; default = 2222; };
    tailscale.tcpPorts = lib.mkOption {
      type = lib.types.listOf lib.types.port;
      default = [ 2222 ];
    };
    appUrl = lib.mkOption {
      type = lib.types.str;
      default = "https://forgejo.fiordland-gar.ts.net";
    };
    sshDomain = lib.mkOption {
      type = lib.types.str;
      default = "forgejo.fiordland-gar.ts.net";
    };
  };

  config = lib.mkIf cfg.enable {
    virtualisation.oci-containers.backend = "podman";
    virtualisation.oci-containers.containers.forgejo.autoStart = true;
    networking.firewall.allowedTCPPorts = lib.optionals cfg.openFirewall [ cfg.sshPort ];
    systemd.services.podman-forgejo = {
      after = [ "network-online.target" ];
      wants = [ "network-online.target" ];
    };
  };
}

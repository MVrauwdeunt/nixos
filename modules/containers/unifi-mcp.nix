{ config, lib, ... }:

let
  cfg = config.apps.unifi-mcp;
in
{
  imports = [
    (import ./common.nix {
      name = "unifi-mcp";
      inherit (cfg) image;

      port = 13000;
      containerPort = 3000;
      bindAddress = cfg.listenAddress;

      mountConfig = false;
      createDataDir = false;
      usePuidPgid = false;
      tailscaleDefault = false;

      environment = {
        UNIFI_NETWORK_HOST = "192.168.100.150";
        UNIFI_NETWORK_PORT = "8443";
        UNIFI_NETWORK_SITE = "default";
        UNIFI_NETWORK_CONTROLLER_TYPE = "proxy";

        UNIFI_NETWORK_USERNAME = "wraith";
        UNIFI_NETWORK_PASSWORD_FILE = "/run/secrets/unifi-password";

        UNIFI_NETWORK_VERIFY_SSL = "true";
        UNIFI_NETWORK_SSL_FINGERPRINT = "b7a77eeccd42a0b6f5d2f1c88d8c47950466b4b9a0e670d4c4c0420c3549e54a";

        UNIFI_MCP_HTTP_ENABLED = "true";
        UNIFI_MCP_HTTP_FORCE = "true";
        UNIFI_MCP_HTTP_TRANSPORT = "streamable-http";
        UNIFI_MCP_STDIO_ENABLED = "false";
        UNIFI_MCP_HOST = "0.0.0.0";
        UNIFI_MCP_PORT = "3000";

        UNIFI_MCP_ALLOWED_HOSTS = "localhost,localhost:*,127.0.0.1,127.0.0.1:*,sif.fiordland-gar.ts.net,sif.fiordland-gar.ts.net:*";
        UNIFI_MCP_ENABLE_DNS_REBINDING_PROTECTION = "true";

        UNIFI_MCP_HTTP_AUTH_TOKEN_FILE = "/run/secrets/mcp-token";

        UNIFI_TOOL_REGISTRATION_MODE = "lazy";
        UNIFI_NETWORK_TOOL_PERMISSION_MODE = "confirm";

        UNIFI_POLICY_NETWORK_CREATE = "false";
        UNIFI_POLICY_NETWORK_UPDATE = "false";
        UNIFI_POLICY_NETWORK_DELETE = "false";

        UNIFI_REDACT_SENSITIVE_FIELDS = "true";
        UNIFI_MCP_LOG_LEVEL = "INFO";
      };

      extraVolumes = [
        "${config.sops.secrets."sif/unifi_mcp_password".path}:/run/secrets/unifi-password:ro"
        "${config.sops.secrets."sif/unifi_mcp_bearer_token".path}:/run/secrets/mcp-token:ro"
      ];

      extraOptions = [
        "--cap-drop=ALL"
        "--security-opt=no-new-privileges"
      ];
    })
  ];

  options.apps.unifi-mcp.listenAddress = lib.mkOption {
    type = lib.types.str;
    default = "127.0.0.1";
    description = "Host address for UniFi MCP.";
  };

  options.apps.unifi-mcp.image = lib.mkOption {
    type = lib.types.str;
    default = "ghcr.io/sirkirby/unifi-network-mcp:0.60.0@sha256:e8ecc9d87961b3a5d2a824c9242a36a0eb4ee60a6839d798e1badf11d4c0e974";
    description = "UniFi Network MCP container image.";
  };

  config = lib.mkIf cfg.enable {
    sops.secrets = lib.genAttrs [
      "sif/unifi_mcp_password"
      "sif/unifi_mcp_bearer_token"
    ] (_: {
      mode = "0400";
      restartUnits = [ "podman-unifi-mcp.service" ];
    });

    networking.firewall.interfaces.tailscale0.allowedTCPPorts = [
      cfg.port
    ];

    systemd.services.podman-unifi-mcp = {
      after = [ "podman-unifi-os-server.service" "tailscaled.service" ];
      wants = [ "podman-unifi-os-server.service" "tailscaled.service" ];
    };
  };
}

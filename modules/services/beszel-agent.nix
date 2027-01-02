{ config, lib, ... }:

with lib;

let
  cfg = config.apps.beszel-agent;
in
{
  options.apps.beszel-agent = {
    enable = mkEnableOption "Beszel agent";

    sshOnly = mkOption {
      type = types.bool;
      default = true;
      description = "SSH-only monitoring over Tailscale.";
    };
  };

  config = mkIf cfg.enable {
    sops.secrets."beszel/agent" = {
      sopsFile = ../../secrets.yaml;
    };

    services.beszel.agent = {
      enable = true;
      openFirewall = false;

      environmentFile =
        config.sops.secrets."beszel/agent".path;
    };

    systemd.services.beszel-agent = {
      environment.DATA_DIR = "/var/lib/beszel-agent";

      serviceConfig = {
        # Persist agent state across service restarts.
        StateDirectory = "beszel-agent";
        StateDirectoryMode = "0700";

        # Disable outgoing WebSocket connections in SSH-only mode.
        UnsetEnvironment = optionals cfg.sshOnly [
          "HUB_URL"
          "TOKEN"
          "TOKEN_FILE"
          "DISABLE_SSH"
          "LISTEN"
        ];
      };
    };

    # Allow SSH monitoring through Tailscale only.
    networking.firewall.interfaces.tailscale0.allowedTCPPorts =
      optionals cfg.sshOnly [ 45876 ];
  };
}

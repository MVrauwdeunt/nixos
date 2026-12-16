{ config, lib, pkgs, ... }:

let
  cfg = config.apps.hyperion;
in
{
  options.apps.hyperion = {
    enable = lib.mkEnableOption "Hyperion ambient lighting";

    package = lib.mkPackageOption pkgs "hyperion-ng" {};

    openFirewall = lib.mkOption {
      type = lib.types.bool;
      default = true;
      description = "Open Hyperion API and discovery ports";
    };
  };

  config = lib.mkIf cfg.enable {

    users.groups.hyperion = {};

    users.users.hyperion = {
      isSystemUser = true;
      group = "hyperion";
      extraGroups = [ "video" ];
      home = "/var/lib/hyperion";
    };

    environment.systemPackages = [
      cfg.package
      pkgs.v4l-utils
    ];

    systemd.services.hyperion = {
      description = "Hyperion ambient lighting";

      wantedBy = [ "multi-user.target" ];
      wants = [ "network-online.target" ];
      after = [ "network-online.target" ];

      environment = {
        QT_QPA_PLATFORM = "offscreen";
        HOME = "/var/lib/hyperion";
      };

      serviceConfig = {
        User = "hyperion";
        Group = "hyperion";

        StateDirectory = "hyperion";
        StateDirectoryMode = "0700";
        WorkingDirectory = "/var/lib/hyperion";

        ExecStart = ''
          ${cfg.package}/bin/hyperiond \
            --userdata /var/lib/hyperion \
            --service
        '';

        Restart = "on-failure";
        RestartSec = 2;
      };
    };

    networking.firewall = lib.mkIf cfg.openFirewall {
      allowedTCPPorts = [
        8090
        8092
        19400
        19444
        19445
      ];

      allowedUDPPorts = [
        1900
        5353
      ];
    };
  };
}

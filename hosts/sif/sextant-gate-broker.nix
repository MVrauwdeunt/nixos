{ config, inputs, pkgs, ... }:

let
  gate = import ../../pkgs/sextant-gate-runner.nix {
    inherit inputs pkgs;
  };

  port = 8093;
in
{
  sops.secrets."sextant/gate-broker" = {
    sopsFile = ./sextant-secrets.yaml;
    key = "gate-broker";

    owner = "root";
    group = "root";
    mode = "0400";

    restartUnits = [ "sextant-gate-broker.service" ];
  };

  systemd.services.sextant-gate-broker = {
    description = "Sextant outbound-worker gate broker";

    wantedBy = [ "multi-user.target" ];

    serviceConfig = {
      DynamicUser = true;

      ExecStart =
        "${gate}/bin/gate-runner --broker-addr 127.0.0.1:${toString port}";

      EnvironmentFile =
        config.sops.secrets."sextant/gate-broker".path;

      Restart = "on-failure";
      RestartSec = "5s";

      NoNewPrivileges = true;
      PrivateTmp = true;
      ProtectSystem = "strict";
      ProtectHome = true;

      RestrictAddressFamilies = [
        "AF_INET"
        "AF_INET6"
        "AF_UNIX"
      ];
    };
  };

  # Only Brokkr's outbound connection requires this service.
  my.tailscaleServices.local.sextant-gate = {
    enable = true;
    serviceName = "sextant-gate";
    inherit port;
    systemdUnit = "sextant-gate-broker.service";
  };
}

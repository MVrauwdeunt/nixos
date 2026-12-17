{ config, pkgs, ... }:

let
  renovateUser = "renovate";
  renovateHome = "/var/lib/renovate";

  renovateImage = "docker.io/renovate/renovate:45.39.3-full@sha256:fc96e3a067b5a7cbc97abe44932c29c621286b998e052b15cdf5c25befb6f974";

in
{
  # Dedicated unprivileged Renovate account.
  users.groups.renovate = {};

  users.users.renovate = {
    isNormalUser = true;
    group = renovateUser;

    description = "Renovate Dependency Automation";

    home = renovateHome;
    createHome = true;
    homeMode = "0700";

    shell = pkgs.shadow + "/bin/nologin";
    hashedPassword = "!";

    extraGroups = [];
    autoSubUidGidRange = true;
    linger = true;
  };

  # Rootless Renovate service.
  systemd.services.renovate = {
    description = "Brokkr Renovate Dependency Automation";

    wants = [
      "network-online.target"
      "tailscaled.service"
      "dnsmasq.service"
    ];

    after = [
      "network-online.target"
      "tailscaled.service"
      "dnsmasq.service"
      "systemd-user-sessions.service"
    ];

    path = [
      pkgs.podman
      pkgs.passt
      pkgs.coreutils
      pkgs.systemd
    ];

    environment = {
      HOME = renovateHome;
      LOG_LEVEL = "info";

      RENOVATE_PLATFORM = "forgejo";
      RENOVATE_ENDPOINT = "https://forgejo.fiordland-gar.ts.net/api/v1/";
      RENOVATE_REPOSITORIES = "zanbee/nixos";
      RENOVATE_BASE_DIR = "/tmp/renovate";

      RENOVATE_AUTODISCOVER = "false";
      RENOVATE_ONBOARDING = "false";
      RENOVATE_REQUIRE_CONFIG = "required";

      TZ = "Europe/Amsterdam";
    };

    script = ''
      set -euo pipefail

      uid=$(id -u)

      export XDG_RUNTIME_DIR="/run/user/$uid"
      export DBUS_SESSION_BUS_ADDRESS="unix:path=$XDG_RUNTIME_DIR/bus"

      # Wait for the rootless user runtime.
      for attempt in $(seq 1 30); do
        if [ -S "$XDG_RUNTIME_DIR/bus" ]; then
          break
        fi
        sleep 1
      done

      test -S "$XDG_RUNTIME_DIR/bus"

      # Pass the credential without exposing it in command arguments.
      export RENOVATE_TOKEN
      RENOVATE_TOKEN=$(cat "$CREDENTIALS_DIRECTORY/renovate-token")

      export RENOVATE_GITHUB_COM_TOKEN
      RENOVATE_GITHUB_COM_TOKEN=$(cat "$CREDENTIALS_DIRECTORY/renovate-github-token")

      exec podman run \
        --rm \
        --name brokkr-renovate \
        --pull=missing \
        --network=pasta \
        --cap-drop=all \
        --security-opt=no-new-privileges \
        --pids-limit=512 \
        --memory=2g \
        --cpus=2 \
        --env RENOVATE_GITHUB_COM_TOKEN \
        --env RENOVATE_TOKEN \
        --env RENOVATE_PLATFORM \
        --env RENOVATE_ENDPOINT \
        --env RENOVATE_REPOSITORIES \
        --env RENOVATE_BASE_DIR \
        --env RENOVATE_AUTODISCOVER \
        --env RENOVATE_ONBOARDING \
        --env RENOVATE_REQUIRE_CONFIG \
        --env LOG_LEVEL \
        --env TZ \
        ${renovateImage}
    '';

    serviceConfig = {
      Type = "oneshot";

      User = renovateUser;
      Group = renovateUser;

      WorkingDirectory = renovateHome;

      LoadCredential = [
        "renovate-token:${config.sops.secrets."renovate-token".path}"
        "renovate-github-token:${config.sops.secrets."renovate-github-token".path}"
      ];

      Delegate = true;
      UMask = "0077";

      TimeoutStartSec = "30min";

      Restart = "no";
    };
  };

  # Run Renovate every four hours.
  systemd.timers.renovate = {
    description = "Scheduled Renovate dependency scan";
    wantedBy = [ "timers.target" ];

    timerConfig = {
      OnCalendar = "*-*-* 00/4:00:00";
      Persistent = true;
      RandomizedDelaySec = "15m";
      Unit = "renovate.service";
    };
  };
}

{ config, pkgs, ... }:

let
  cacheDir = "/var/lib/nix-ci-cache";
  repository = "https://forgejo.fiordland-gar.ts.net/zanbee/nixos.git";
in
{
  systemd.services.nix-ci-cache = {
    description = "Refresh trusted Nix CI flake inputs";

    wants = [
      "network-online.target"
      "tailscaled.service"
    ];

    after = [
      "network-online.target"
      "tailscaled.service"
      "dnsmasq.service"
    ];

    path = [
      pkgs.git
      pkgs.coreutils
      config.nix.package
    ];

    environment = {
      GIT_TERMINAL_PROMPT = "0";
      GIT_CONFIG_GLOBAL = "/dev/null";
      GIT_CONFIG_NOSYSTEM = "1";
    };

    script = ''
      set -euo pipefail

      cache=${cacheDir}
      cache_bytes=$(du -s -B1 "$cache" | cut -f1)
      free_bytes=$(df -B1 --output=avail "$cache" | tail -n1)

      if (( cache_bytes >= 15 * 1024**3 || free_bytes < 20 * 1024**3 )); then
        echo "Cache refresh stopped: storage threshold reached" >&2
        exit 1
      fi

      work=$(mktemp -d "$RUNTIME_DIRECTORY/work.XXXXXX")
      trap 'rm -rf -- "$work"' EXIT

      # Fetch only the protected main branch.
      git init -q "$work/repo"

      git -C "$work/repo" fetch --depth=1 --no-tags \
        ${repository} refs/heads/main

      mkdir "$work/probe"

      git -C "$work/repo" show FETCH_HEAD:flake.nix \
        > "$work/probe/flake.nix"

      git -C "$work/repo" show FETCH_HEAD:flake.lock \
        > "$work/probe/flake.lock"

      git -C "$work/repo" rev-parse FETCH_HEAD

      # Archive locked inputs without updating the lock file.
      nix flake archive --no-update-lock-file --log-format raw \
        --option extra-substituters "file://$cache" \
        --to "file://$cache" "path:$work/probe"

      du -sh "$cache"
    '';

    serviceConfig = {
      Type = "oneshot";
      User = "root";
      RuntimeDirectory = "nix-ci-cache-refresh";
      RuntimeDirectoryMode = "0700";
      UMask = "0022";
      TimeoutStartSec = "30min";
      Nice = 10;
    };
  };

  systemd.timers.nix-ci-cache = {
    description = "Refresh Nix CI cache every two hours";
    wantedBy = [ "timers.target" ];

    timerConfig = {
      OnCalendar = "*-*-* 00/2:15:00";
      Persistent = true;
      RandomizedDelaySec = "5min";
    };
  };
}

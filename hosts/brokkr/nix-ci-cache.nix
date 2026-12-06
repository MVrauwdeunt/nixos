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
      pkgs.findutils
      pkgs.jq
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
      state="$STATE_DIRECTORY/manifest"
      work=$(mktemp -d "$RUNTIME_DIRECTORY/work.XXXXXX")
      pending=""

      cleanup() {
        rm -rf -- "$work"

        if [ -n "$pending" ]; then
          rm -f -- "$pending"
        fi
      }

      trap cleanup EXIT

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

      # Calculate a stable fingerprint of the flake inputs.
      fingerprint=$(
        cd "$work/probe"
        sha256sum flake.nix flake.lock |
          sha256sum | cut -d ' ' -f1
      )

      echo "Flake fingerprint: $fingerprint"

      # Validate the previously recorded cache files.
      if [ -f "$state" ]; then
        previous=$(head -n1 "$state")
        tail -n +2 "$state" > "$work/checksums"

        if ! [ -s "$work/checksums" ] ||
           ! (
             cd "$cache"
             sha256sum --check --strict --quiet "$work/checksums"
           ); then
          echo "Cache integrity check failed" >&2
          echo "Manual cache recovery required" >&2
          exit 1
        fi

        echo "Cache integrity check passed"

        if [ "$fingerprint" = "$previous" ]; then
          echo "Flake inputs unchanged; skipping archive"
          du -sh "$cache"
          exit 0
        fi
      fi

      # Check storage availability before downloading.
      cache_bytes=$(du -s -B1 "$cache" | cut -f1)
      free_bytes=$(df -B1 --output=avail "$cache" | tail -n1)

      if (( cache_bytes >= 15 * 1024**3 || free_bytes < 20 * 1024**3 )); then
        echo "Cache refresh stopped: storage threshold reached" >&2
        exit 1
      fi

      echo "Refreshing flake inputs"

      nix flake archive --json \
        --no-update-lock-file --log-format raw \
        --option extra-substituters "file://$cache" \
        --to "file://$cache" "path:$work/probe" \
        > "$work/archive.json"

      # Extract and verify the archived store paths.
      jq -er '
        [.. | objects | .path? | strings]
        | unique
        | if length > 0 then .[]
          else error("No archived store paths")
          end
      ' "$work/archive.json" > "$work/paths"

      nix store verify --store "file://$cache" \
        --stdin < "$work/paths"

      # Check storage usage after the archive operation.
      cache_bytes=$(du -s -B1 "$cache" | cut -f1)
      free_bytes=$(df -B1 --output=avail "$cache" | tail -n1)

      if (( cache_bytes >= 15 * 1024**3 || free_bytes < 20 * 1024**3 )); then
        echo "Cache storage threshold exceeded after refresh" >&2
        exit 1
      fi

      # Record checksums only after successful validation.
      (
        cd "$cache"

        find . -type f \
          \( -name '*.narinfo' -o -path './nar/*' \) \
          -print0 |
          sort -z |
          xargs -0 -r sha256sum
      ) > "$work/checksums"

      test -s "$work/checksums"

      # Publish the fingerprint and manifest atomically.
      pending=$(mktemp "$STATE_DIRECTORY/manifest.XXXXXX")

      {
        printf '%s\n' "$fingerprint"
        cat "$work/checksums"
      } > "$pending"

      mv -T -- "$pending" "$state"
      pending=""

      echo "Cache manifest updated"
      du -sh "$cache"
    '';

    serviceConfig = {
      Type = "oneshot";
      User = "root";
      RuntimeDirectory = "nix-ci-cache-refresh";
      RuntimeDirectoryMode = "0700";
      StateDirectory = "nix-ci-cache-state";
      StateDirectoryMode = "0700";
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

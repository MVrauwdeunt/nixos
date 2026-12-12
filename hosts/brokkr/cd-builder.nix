{ config, pkgs, ... }:

let
  builderUser = "cd-builder";
  stateDir = "/var/lib/brokkr-cd";
  repository = "https://forgejo.fiordland-gar.ts.net/zanbee/nixos.git";
in
{
  # Dedicated unprivileged CD account.
  users.groups.cd-builder = {};

  users.users.cd-builder = {
    isSystemUser = true;
    group = builderUser;
    description = "Brokkr Continuous Delivery Builder";
    home = stateDir;
    createHome = false;
    shell = pkgs.shadow + "/bin/nologin";
    hashedPassword = "!";
    extraGroups = [];
  };

  systemd.services = let
    planner = {
      description = "Evaluate and plan managed NixOS systems";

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
        config.nix.package
        pkgs.git
        pkgs.jq
        pkgs.python3
        pkgs.coreutils
        pkgs.util-linux
      ];

      environment = {
        HOME = stateDir;
        NIX_REMOTE = "daemon";
        GIT_TERMINAL_PROMPT = "0";
        GIT_CONFIG_GLOBAL = "/dev/null";
        GIT_CONFIG_NOSYSTEM = "1";
      };

      script = ''
        set -euo pipefail

        # Serialize planning and build operations.
        exec 9>"$STATE_DIRECTORY/.lock"
        flock -n 9 || {
          echo "ERROR: Another CD operation is active" >&2
          exit 1
        }

        # Never expose a stale plan after a failed planning attempt.
        rm -f "$STATE_DIRECTORY/latest-plan.json"

        # Resolve the approved production baseline.
        remote=$(git ls-remote --exit-code \
          ${repository} refs/heads/production)

        read -r baseline ref <<< "$remote"

        if [[ ! "$baseline" =~ ^[0-9a-f]{40}$ ]] ||
           [[ "$ref" != "refs/heads/production" ]]; then
          echo "ERROR: Invalid production revision" >&2
          exit 1
        fi

        echo "Production baseline: $baseline"

        # Check available storage before evaluation.
        available=$(df -B1 --output=avail "$STATE_DIRECTORY" | tail -n1)

        if (( available < 20 * 1024**3 )); then
          echo "ERROR: Insufficient free disk space" >&2
          exit 1
        fi

        work=$(mktemp -d "$STATE_DIRECTORY/.plan.XXXXXX")
        trap 'rm -rf -- "$work"' EXIT

        # Resolve and pin the current main revision.
        remote=$(git ls-remote --exit-code \
          ${repository} refs/heads/main)

        read -r revision ref <<< "$remote"

        if [[ ! "$revision" =~ ^[0-9a-f]{40}$ ]] ||
           [[ "$ref" != "refs/heads/main" ]]; then
          echo "ERROR: Invalid repository revision" >&2
          exit 1
        fi

        flake="git+${repository}?ref=refs/heads/main&rev=$revision&shallow=1"

        echo "Candidate revision: $revision"

        # Discover managed systems from the deployment inventory.
        nix eval \
          --no-update-lock-file \
          --json \
          "$flake#deploy.nodes" \
          --apply builtins.attrNames \
          > "$work/hosts.json"

        jq -e '
          type == "array" and
          length > 0 and
          all(.[];
            type == "string" and
            test("^[A-Za-z0-9][A-Za-z0-9._-]*$")
          ) and
          (length == (unique | length))
        ' "$work/hosts.json" >/dev/null

        echo "Managed systems:"
        jq -r '.[]' "$work/hosts.json"

        # Evaluate only managed NixOS configurations.
        names=$(jq -r '.[] | @json' "$work/hosts.json")

        expression="configs: builtins.listToAttrs (
          map (name: {
            inherit name;
            value = (builtins.getAttr name configs)
              .config.system.build.toplevel.drvPath;
          }) [ $names ]
        )"

        nix eval \
          --no-update-lock-file \
          --option allow-import-from-derivation true \
          --option max-jobs 2 \
          --option cores 2 \
          --json \
          "$flake#nixosConfigurations" \
          --apply "$expression" \
          > "$work/candidate.json"

        # Use the build manifest of the exact approved revision.
        baselineManifest="$STATE_DIRECTORY/builds/$baseline/result.json"

        if [[ ! -r "$baselineManifest" ]]; then
          echo "ERROR: Missing build manifest for production $baseline" >&2
          exit 1
        fi

        jq -e --arg revision "$baseline" '
          select(.schema == 1 and .revision == $revision and
                 .status == "built" and
                 (.systems | type == "object" and length > 0))
          | .systems | map_values(.derivation)
        ' "$baselineManifest" > "$work/previous.json"

        # Compare the candidate against the approved baseline.
        python3 -B ${../../cd/plan-builds.py} \
          "$work/candidate.json" \
          --previous "$work/previous.json" \
          > "$work/plan.json"

        # Publish the candidate plan atomically.
        jq -n \
          --arg revision "$revision" \
          --arg baseline "$baseline" \
          --slurpfile candidate "$work/candidate.json" \
          --slurpfile plan "$work/plan.json" \
          '{
            schema: 1,
            revision: $revision,
            baseline: $baseline,
            candidate: $candidate[0],
            plan: $plan[0]
          }' > "$work/result.json"

        mv -T "$work/result.json" \
          "$STATE_DIRECTORY/latest-plan.json"

        jq . "$STATE_DIRECTORY/latest-plan.json"

        echo "PASS: Candidate build plan generated"
      '';

      serviceConfig = {
        Type = "oneshot";
        User = builderUser;
        Group = builderUser;

        StateDirectory = "brokkr-cd";
        StateDirectoryMode = "0700";
        WorkingDirectory = stateDir;

        UMask = "0077";
        TimeoutStartSec = "30min";
        Nice = 10;

        NoNewPrivileges = true;
        PrivateTmp = true;
        ProtectSystem = "strict";
        ProtectHome = true;
      };
    };
  in {
    brokkr-cd-plan = planner;

    brokkr-cd-build = planner // {
      description = "Plan and build managed NixOS systems";

      script = planner.script + ''
        revision=$(jq -er '.revision' "$STATE_DIRECTORY/latest-plan.json")
        handoff="/var/lib/brokkr-cd-handoff"

        [[ "$revision" =~ ^[0-9a-f]{40}$ ]]

        # Invalidate previous handoff before rebuilding.
        rm -f "$handoff/$revision.json"

        ${pkgs.bash}/bin/bash ${../../cd/build-hosts.sh} \
          "$STATE_DIRECTORY/latest-plan.json" \
          "$STATE_DIRECTORY"

        # Publish the completed build manifest atomically.
        manifest=$(mktemp "$handoff/.manifest.XXXXXX")

        install -m 0640 \
          "$STATE_DIRECTORY/builds/$revision/result.json" \
          "$manifest"

        mv -T "$manifest" "$handoff/$revision.json"

        echo "PASS: Build manifest available for publication"
      '';

      serviceConfig = planner.serviceConfig // {
        TimeoutStartSec = "2h";
      };
    };
  };
}

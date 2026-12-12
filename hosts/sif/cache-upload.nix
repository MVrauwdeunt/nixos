{ config, pkgs, ... }:

let
  user = "cache-publisher";
  cacheMount = config.my.nixBinaryCache.mountPoint;
  cacheRoot = "${cacheMount}/public";
  sshd = "${config.services.openssh.package}/bin/sshd";

  uploadCommand = pkgs.writeShellScript "cache-upload" ''
    set -euo pipefail

    # Refuse uploads when the dedicated cache volume is missing.
    ${pkgs.util-linux}/bin/mountpoint -q "${cacheMount}" || {
      echo "ERROR: Cache storage is not mounted" >&2
      exit 1
    }

    exec ${pkgs.rrsync}/bin/rrsync \
      -wo \
      -no-del \
      -no-overwrite \
      -munge \
      "${cacheRoot}"
  '';

  authorizedKeys = pkgs.writeText "cache-publisher-authorized-keys" ''
    restrict,from="100.64.209.41" ${builtins.readFile ./cache-publisher.pub}
  '';

  sshdConfig = pkgs.writeText "sshd-cache-config" ''
    Port 2222
    ListenAddress 100.108.247.120
    HostKey /etc/ssh/ssh_host_ed25519_key

    UsePAM yes
    StrictModes yes

    PermitRootLogin no
    PasswordAuthentication no
    KbdInteractiveAuthentication no
    PubkeyAuthentication yes
    AuthenticationMethods publickey

    AllowUsers cache-publisher@100.64.209.41
    AuthorizedKeysFile /etc/ssh/cache-publisher-authorized-keys

    DisableForwarding yes
    PermitTTY no
    PermitUserRC no
    PermitUserEnvironment no
    X11Forwarding no

    ForceCommand ${uploadCommand}
    LogLevel VERBOSE
  '';
in
{
  # Install a regular file to satisfy OpenSSH StrictModes.
  environment.etc."ssh/cache-publisher-authorized-keys" = {
    source = authorizedKeys;
    mode = "0444";
    user = "root";
    group = "root";
  };

  users.groups.cache-publisher = {};

  users.users.cache-publisher = {
    isSystemUser = true;
    group = user;
    description = "Brokkr binary cache publisher";
    home = "/var/empty";
    createHome = false;
    shell = "${pkgs.dash}/bin/dash";
    hashedPassword = "!";
  };

  networking.firewall.interfaces.tailscale0.allowedTCPPorts = [
    2222
  ];

  systemd.services.sshd-cache = {
    description = "Restricted SSH binary cache upload endpoint";

    wantedBy = [ "multi-user.target" ];

    wants = [
      "tailscaled.service"
      "nix-cache-prepare.service"
    ];

    after = [
      "tailscaled.service"
      "nix-cache-prepare.service"
    ];

    unitConfig = {
      ConditionPathIsMountPoint = cacheMount;
      StartLimitIntervalSec = 0;
    };

    preStart = ''
      ${pkgs.util-linux}/bin/mountpoint -q "${cacheMount}"

      ${pkgs.coreutils}/bin/install \
        -d -m 0755 \
        -o ${user} -g ${user} \
        "${cacheRoot}"

      ${sshd} -t -f ${sshdConfig}
    '';

    serviceConfig = {
      Type = "simple";
      ExecStart = "${sshd} -D -e -f ${sshdConfig}";
      Restart = "on-failure";
      RestartSec = "10s";
    };
  };
}

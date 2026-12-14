{ ... }:

{
  security.apparmor.policies.asgard-rspamd = {
    state = "enforce";

    profile = ''
      profile asgard-rspamd flags=(enforce,attach_disconnected.path=/att/asgard-rspamd/) {

        # Nix store libraries and configuration
        /nix/store/** mr,

        # Required executables
        /nix/store/*-rspamd-*/bin/rspamd ix,
        /nix/store/*-rspamd-*/bin/rspamd-* ix,
        /nix/store/*-rspamd-*/bin/rspamadm ix,
        /nix/store/*-rspamd-*/bin/rspamadm-* ix,
        /nix/store/*-bash-*/bin/bash ix,
        /nix/store/*-coreutils-*/bin/coreutils ix,
        /nix/store/*-coreutils-*/bin/chmod ix,
        /nix/store/*-dkim-keygen-openmailbox.nl-ratatosk-* ix,

        # Rspamd configuration
        /etc/rspamd/ r,
        /etc/rspamd/** r,

        # Application state and filter databases
        /var/lib/rspamd/ r,
        owner /var/lib/rspamd/** rwk,

        # DKIM key generation and signing
        /var/dkim/ r,
        owner /var/dkim/openmailbox.nl.ratatosk-*.{key,txt} rw,

        # Runtime directories
        /run/rspamd/ rw,
        owner /run/rspamd/** rwk,

        # Redis socket
        /run/redis-rspamd/redis.sock rw,
        /att/asgard-rspamd/run/redis-rspamd/redis.sock rw,

        # Rspamd sockets
        /run/rspamd/*.sock rw,
        /att/asgard-rspamd/run/rspamd/*.sock rw,
        /var/lib/rspamd/rspamd.sock rw,
        /att/asgard-rspamd/var/lib/rspamd/rspamd.sock rw,

        # Runtime resources
        /dev/null rw,
        /dev/random r,
        /dev/urandom r,
        /proc/sys/vm/overcommit_memory r,
        /sys/kernel/mm/transparent_hugepage/enabled r,
        /sys/devices/system/cpu/online r,
        /etc/resolv.conf r,
        /etc/hosts r,
        /etc/ssl/certs/ca-certificates.crt r,

        # Network access
        network inet stream,
        network inet6 stream,
        network inet dgram,
        network inet6 dgram,
        network unix,

        # Service lifecycle
        signal (receive) peer=unconfined,
        signal peer=asgard-rspamd,
      }
    '';
  };

  # Require AppArmor before starting Rspamd
  systemd.services.rspamd = {
    after = [ "apparmor.service" ];
    requires = [ "apparmor.service" ];
    serviceConfig.AppArmorProfile = "asgard-rspamd";
  };
}

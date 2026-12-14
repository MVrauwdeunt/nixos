{ ... }:

{
  security.apparmor.policies.asgard-dovecot = {
    state = "enforce";

    profile = ''
      profile asgard-dovecot flags=(enforce,attach_disconnected.path=/att/asgard-dovecot/) {

        # Nix store libraries and configuration
        /nix/store/** mr,

        # Dovecot executables
        /nix/store/*-dovecot-*/bin/{dovecot,doveadm,doveconf} ix,
        /nix/store/*-dovecot-*/libexec/dovecot/{anvil,auth,config,imap,imap-login,lmtp,log,quota-status,stats} ix,
        /nix/store/*-dovecot-*/libexec/dovecot/{dns-client,indexer,indexer-worker,dict,dict-expire,imap-hibernate,doveadm-server} ix,

        # Startup scripts and utilities
        /nix/store/*-unit-script-dovecot-pre-start/bin/dovecot-pre-start ix,
        /nix/store/*-generate-password-file ix,
        /nix/store/*-bash-*/bin/bash ix,
        /nix/store/*-coreutils-*/bin/coreutils ix,
        /nix/store/*-coreutils-*/bin/{cat,rm,mkdir,chgrp,chmod,chown} ix,
        /nix/store/*-gnused-*/bin/sed ix,

        # Dovecot configuration
        /etc/dovecot/ r,
        /etc/dovecot/** r,

        # Mailboxes
        /var/vmail/ rw,
        owner /var/vmail/** rwkl,

        # Application state
        /var/lib/dovecot/ rw,
        /var/lib/dovecot/** rwkl,

        # Runtime directories and sockets
        /run/dovecot2/ rw,
        /run/dovecot2/** rwk,
        /att/asgard-dovecot/run/dovecot2/ rw,
        /att/asgard-dovecot/run/dovecot2/** rwk,

        # TLS certificate and private key
        /var/lib/acme/ratatosk.openmailbox.nl/fullchain.pem r,
        /var/lib/acme/ratatosk.openmailbox.nl/key.pem r,

        # Mail authentication secrets
        /run/secrets.d/[0-9]*/ratatosk/mail/{authelia,m-vrauwdeunt,paperless,zanbee}-password r,
        /run/secrets.d/[0-9]*/sif/parse-dmarc/imap-password r,

        # Private temporary files and Sieve cache
        /tmp/ r,
        owner /tmp/** rwk,
        /var/tmp/ r,
        owner /var/tmp/** rwk,

        # Runtime resources
        /dev/null rw,
        /dev/random r,
        /dev/urandom r,
        /proc/[0-9]*/{stat,status} r,
        /etc/nsswitch.conf r,
        /etc/resolv.conf r,
        /etc/hosts r,
        /etc/ssl/certs/ca-certificates.crt r,
        /run/systemd/notify rw,

        # Required service capabilities
        capability chown,
        capability dac_override,
        capability fowner,
        capability kill,
        capability net_bind_service,
        capability setgid,
        capability setuid,
        capability sys_chroot,
        capability sys_resource,

        # Network access
        network inet stream,
        network inet6 stream,
        network inet dgram,
        network inet6 dgram,
        network unix,

        # Service lifecycle
        signal (receive) peer=unconfined,
        signal peer=asgard-dovecot,
      }
    '';
  };

  # Require AppArmor before starting Dovecot
  systemd.services.dovecot = {
    after = [ "apparmor.service" ];
    requires = [ "apparmor.service" ];
    serviceConfig.AppArmorProfile = "asgard-dovecot";
  };
}

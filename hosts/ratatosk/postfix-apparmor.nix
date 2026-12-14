{ ... }:

{
  security.apparmor.policies.asgard-postfix = {
    state = "enforce";

    profile = ''
      profile asgard-postfix flags=(enforce,attach_disconnected.path=/att/asgard-postfix/) {

        # Nix store libraries and configuration
        /nix/store/** mr,

        # Postfix management commands
        /nix/store/*-postfix-[0-9]*/bin/{postfix,postconf,postlog,postsuper,postqueue,postmap,postalias} ix,

        # Postfix daemons
        /nix/store/*-postfix-[0-9]*/libexec/postfix/{master,pickup,qmgr,cleanup,smtp,smtpd,lmtp} ix,
        /nix/store/*-postfix-[0-9]*/libexec/postfix/{anvil,bounce,discard,error,flush,local,proxymap,trivial-rewrite,scache,showq,tlsmgr,verify,virtual} ix,

        # Postfix lifecycle scripts
        /nix/store/*-postfix-[0-9]*/libexec/postfix/{postfix-script,.postfix-script-wrapped,post-install,.post-install-wrapped} ix,

        # Required system utilities
        /nix/store/*-bash-*/bin/{bash,sh} ix,
        /nix/store/*-coreutils-*/bin/coreutils ix,
        /nix/store/*-coreutils-*/bin/{cat,ls,sort,uname,readlink,dirname,basename,chmod,chown,chgrp,mkdir,rm,mv,touch,kill,sleep,test,id} ix,
        /nix/store/*-gnused-*/bin/sed ix,
        /nix/store/*-gnugrep-*/bin/grep ix,
        /nix/store/*-findutils-*/bin/find ix,

        # Postfix configuration
        /etc/postfix/ r,
        /etc/postfix/** rk,
        /var/lib/postfix/ r,
        /var/lib/postfix/conf/ r,
        /var/lib/postfix/conf/** rk,

        # Queue and application state
        /var/lib/postfix/queue/ rw,
        /var/lib/postfix/queue/** rwkl,
        /var/lib/postfix/data/ rw,
        /var/lib/postfix/data/** rwkl,

        # Dovecot integration
        /run/dovecot2/{auth,dovecot-lmtp,quota-status} rw,
        /att/asgard-postfix/run/dovecot2/{auth,dovecot-lmtp,quota-status} rw,

        # Rspamd integration
        /run/rspamd/rspamd-milter.sock rw,
        /att/asgard-postfix/run/rspamd/rspamd-milter.sock rw,

        # TLS policy integration
        /run/postfix-tlspol/tlspol.sock rw,
        /att/asgard-postfix/run/postfix-tlspol/tlspol.sock rw,

        # TLS certificate and private key
        /var/lib/acme/ratatosk.openmailbox.nl/fullchain.pem r,
        /var/lib/acme/ratatosk.openmailbox.nl/key.pem r,

        # Runtime resources
        /dev/null rw,
        /dev/random r,
        /dev/urandom r,
        /dev/log rw,
        /run/systemd/journal/dev-log rw,
        /att/asgard-postfix/run/systemd/journal/dev-log rw,

        /etc/resolv.conf r,
        /etc/nsswitch.conf r,
        /etc/hosts r,
        /etc/services r,
        /etc/ssl/certs/ca-certificates.crt r,

        owner /proc/[0-9]*/{maps,status,cgroup} r,
        /proc/sys/kernel/ngroups_max r,
        /sys/devices/system/cpu/online r,
        /sys/fs/cgroup/system.slice/cpu.max r,

        # Private temporary files
        /tmp/ r,
        owner /tmp/** rwk,
        /var/tmp/ r,
        owner /var/tmp/** rwk,

        # Required capabilities
        capability dac_read_search,
        capability setgid,
        capability setuid,
        capability net_bind_service,
        capability sys_resource,
        capability kill,

        # Network access
        network inet stream,
        network inet6 stream,
        network inet dgram,
        network inet6 dgram,
        network unix,

        # Service lifecycle
        signal (receive) peer=unconfined,
        signal peer=asgard-postfix,
      }
    '';
  };

  # Require AppArmor before starting Postfix
  systemd.services.postfix = {
    after = [ "apparmor.service" ];
    requires = [ "apparmor.service" ];
    serviceConfig.AppArmorProfile = "asgard-postfix";
  };
}

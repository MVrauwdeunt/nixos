{ ... }:

{
  security.apparmor.policies.asgard-nextcloud-phpfpm = {
    state = "enforce";

    profile = ''
      profile asgard-nextcloud-phpfpm flags=(enforce,attach_disconnected.path=/att/asgard-nextcloud-phpfpm/) {

        # Nix store libraries and configuration
        /nix/store/** mr,
        /nix/store/*-nextcloud-config.php rk,

        # Required executables
        /nix/store/*-php-*/bin/php-fpm ix,
        /nix/store/*-php-with-extensions-*/bin/php-fpm ix,
        /nix/store/*-php-with-extensions-*/bin/.php-fpm-wrapped ix,
        /nix/store/*-bash-*/bin/bash ix,
        /nix/store/*-coreutils-*/bin/kill ix,
        /nix/store/*-coreutils-*/bin/coreutils ix,

        # Nextcloud configuration
        /var/lib/nextcloud/ r,
        /var/lib/nextcloud/config/ r,
        owner /var/lib/nextcloud/config/** rwk,

        # Nextcloud application data
        /var/lib/nextcloud/data/ r,
        owner /var/lib/nextcloud/data/** rwk,

        # Installed applications
        /var/lib/nextcloud/store-apps/ r,
        owner /var/lib/nextcloud/store-apps/** rwk,

        # Private temporary files and PHP sessions
        /tmp/ r,
        owner /tmp/** rwk,
        /var/tmp/ r,
        owner /var/tmp/** rwk,

        # PHP-FPM socket
        /run/phpfpm/ rw,
        /run/phpfpm/nextcloud.sock rw,
        /att/asgard-nextcloud-phpfpm/run/phpfpm/nextcloud.sock rw,

        # Nextcloud Redis socket
        /run/redis-nextcloud/redis.sock rw,
        /att/asgard-nextcloud-phpfpm/run/redis-nextcloud/redis.sock rw,

        # PostgreSQL socket
        /run/postgresql/.s.PGSQL.5432 rw,
        /att/asgard-nextcloud-phpfpm/run/postgresql/.s.PGSQL.5432 rw,

        # Disconnected memory mapping
        audit owner /att/asgard-nextcloud-phpfpm/ rw,

        # Runtime resources
        /dev/null rw,
        /dev/random r,
        /dev/urandom r,
        owner /proc/[0-9]*/{maps,status} r,
        /sys/devices/system/cpu/{online,possible} r,
        /sys/devices/system/node/ r,
        /etc/resolv.conf r,
        /etc/hosts r,
        /etc/ssl/certs/ca-certificates.crt r,

        # Systemd watchdog
        /run/systemd/notify rw,

        # PHP-FPM master process capabilities
        capability chown,
        capability setuid,
        capability setgid,
        capability kill,

        # Network access
        network inet stream,
        network inet6 stream,
        network inet dgram,
        network inet6 dgram,
        network netlink raw,
        network netlink dgram,
        network unix,

        # Service lifecycle
        signal (receive) peer=unconfined,
        signal peer=asgard-nextcloud-phpfpm,
      }
    '';
  };

  # Require AppArmor before starting PHP-FPM
  systemd.services.phpfpm-nextcloud = {
    after = [ "apparmor.service" ];
    requires = [ "apparmor.service" ];
    serviceConfig.AppArmorProfile = "asgard-nextcloud-phpfpm";
  };
}

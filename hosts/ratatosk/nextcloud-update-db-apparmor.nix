{ ... }:

{
  security.apparmor.policies.asgard-nextcloud-update-db = {
    state = "enforce";

    profile = ''
      profile asgard-nextcloud-update-db flags=(enforce,attach_disconnected.path=/att/asgard-nextcloud-update-db/) {

        # Nix store libraries and configuration
        /nix/store/** mr,
        /nix/store/*-nextcloud-config.php rk,

        # Required executables
        /nix/store/*-php-*/bin/php ix,
        /nix/store/*-php-with-extensions-*/bin/php ix,
        /nix/store/*-php-with-extensions-*/bin/.php-wrapped ix,
        /nix/store/*-bash-*/bin/bash ix,
        /nix/store/*-coreutils-*/bin/coreutils ix,
        /nix/store/*-nextcloud-occ/bin/nextcloud-occ ix,
        /nix/store/*-unit-script-nextcloud-update-db-start/bin/nextcloud-update-db-start ix,

        # Nextcloud configuration
        /var/lib/nextcloud/ r,
        /var/lib/nextcloud/config/ r,
        owner /var/lib/nextcloud/config/** rk,

        # Nextcloud application data
        /var/lib/nextcloud/data/ r,
        owner /var/lib/nextcloud/data/** rwk,

        # Installed applications
        /var/lib/nextcloud/store-apps/ r,
        owner /var/lib/nextcloud/store-apps/** r,

        # Temporary files
        /tmp/ r,
        owner /tmp/** rwk,
        /var/tmp/ r,
        owner /var/tmp/** rwk,

        # Nextcloud Redis socket
        /run/redis-nextcloud/redis.sock rw,
        /att/asgard-nextcloud-update-db/run/redis-nextcloud/redis.sock rw,

        # PostgreSQL socket
        /run/postgresql/.s.PGSQL.5432 rw,
        /att/asgard-nextcloud-update-db/run/postgresql/.s.PGSQL.5432 rw,

        # Runtime resources
        /dev/null rw,
        /dev/random r,
        /dev/urandom r,
        owner /proc/[0-9]*/{maps,status} r,
        /proc/filesystems r,
        /sys/devices/system/cpu/{online,possible} r,
        /sys/devices/system/node/ r,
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
        signal peer=asgard-nextcloud-update-db,
      }
    '';
  };

  # Require AppArmor before running database maintenance
  systemd.services.nextcloud-update-db = {
    after = [ "apparmor.service" ];
    requires = [ "apparmor.service" ];
    serviceConfig.AppArmorProfile = "asgard-nextcloud-update-db";
  };
}

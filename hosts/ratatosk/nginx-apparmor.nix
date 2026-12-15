{ ... }:

{
  security.apparmor.policies.asgard-nginx = {
    state = "enforce";

    profile = ''
      profile asgard-nginx flags=(enforce,attach_disconnected.path=/att/asgard-nginx/) {

        # Nix store libraries and configuration
        /nix/store/** mr,

        # Required executables
        /nix/store/*-nginx-*/bin/nginx ix,
        /nix/store/*-bash-*/bin/bash ix,
        /nix/store/*-coreutils-*/bin/coreutils ix,
        /nix/store/*-coreutils-*/bin/kill ix,
        /nix/store/*-unit-script-nginx-pre-start/bin/nginx-pre-start ix,

        # ACME HTTP-01 challenges
        /var/lib/acme/acme-challenge/.well-known/acme-challenge/ r,
        /var/lib/acme/acme-challenge/.well-known/acme-challenge/* r,

        # TLS certificates
        /var/lib/acme/{autoconfig.openmailbox.nl,cloud.openmailbox.nl,openmailbox.nl,mta-sts.openmailbox.nl}/{fullchain,chain,key}.pem r,

        # Nextcloud static application files
        /var/lib/nextcloud/store-apps/** r,

        # Nextcloud PHP-FPM socket
        /run/phpfpm/nextcloud.sock rw,
        /att/asgard-nginx/run/phpfpm/nextcloud.sock rw,

        # Nginx runtime directories
        /run/nginx/ rw,
        /run/nginx/** rwk,
        /var/log/nginx/** rw,
        /var/cache/nginx/** rwk,
        /var/lib/nginx/** rwk,

        # Temporary request buffers
        /tmp/nginx_{client_body,proxy,fastcgi,uwsgi,scgi}/ rw,
        /tmp/nginx_{client_body,proxy,fastcgi,uwsgi,scgi}/** rwk,

        # Runtime resources
        /dev/null rw,
        /dev/random r,
        /dev/urandom r,
        /sys/devices/system/cpu/online r,
        /etc/resolv.conf r,
        /etc/hosts r,

        # Required capabilities
        capability net_bind_service,
        capability sys_resource,

        # Network access
        network inet stream,
        network inet6 stream,
        network inet dgram,
        network inet6 dgram,
        network unix,

        # Service lifecycle
        signal (receive) peer=unconfined,
        signal peer=asgard-nginx,
      }
    '';
  };

  # Require AppArmor before starting Nginx
  systemd.services.nginx = {
    after = [ "apparmor.service" ];
    requires = [ "apparmor.service" ];
    serviceConfig.AppArmorProfile = "asgard-nginx";
  };
}

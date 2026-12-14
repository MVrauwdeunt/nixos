{ ... }:

{
  security.apparmor.policies.asgard-automx2 = {
    state = "enforce";

    profile = ''
      profile asgard-automx2 flags=(enforce) {

        # Nix store libraries and application files
        /nix/store/** mr,

        # Required executables
        /nix/store/*-bash-*/bin/bash ix,
        /nix/store/*-python3-*/bin/python3* ix,
        /nix/store/*-python3-*-env/bin/flask ix,
        /nix/store/*-python*-flask-*/bin/flask ix,
        /nix/store/*-python*-flask-*/bin/.flask-wrapped ix,
        /nix/store/*-unit-script-automx2-post-start/bin/automx2-post-start ix,
        /nix/store/*-coreutils-*/bin/coreutils ix,
        /nix/store/*-curl-*-bin/bin/curl ix,

        # Application state
        /var/lib/automx2/ r,
        owner /var/lib/automx2/** rwk,

        # Runtime resources
        /dev/null rw,
        /dev/urandom r,
        /dev/random r,
        /etc/resolv.conf r,
        /proc/sys/vm/overcommit_memory r,
        owner /proc/[0-9]*/maps r,

        # Network access
        network inet stream,
        network inet6 stream,
        network inet dgram,
        network inet6 dgram,
        network unix,

        # Service lifecycle
        signal (receive) peer=unconfined,
        signal peer=asgard-automx2,
      }
    '';
  };

  # Require the AppArmor policy before starting Automx2
  systemd.services.automx2 = {
    after = [ "apparmor.service" ];
    requires = [ "apparmor.service" ];

    serviceConfig.AppArmorProfile = "asgard-automx2";
  };
}

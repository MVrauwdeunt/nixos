{ ... }:

{
  imports = [
    ../../modules/security/crowdsec.nix
    ../../modules/security/acme-dane.nix
  ];

  asgard.security.crowdsec = {
    enable = true;
    firewallBouncer = true;
    publicInterfaces = [ "ens3" ];

    extraCollections = [
      "crowdsecurity/postfix"
      "crowdsecurity/dovecot"
      "crowdsecurity/nginx"
    ];

    extraGroups = [
      "nginx"
    ];

    extraAcquisitions = [
      {
        source = "journalctl";
        journalctl_filter = [
          "_SYSTEMD_UNIT=postfix.service"
        ];
        labels.type = "syslog";
      }
      {
        source = "journalctl";
        journalctl_filter = [
          "_SYSTEMD_UNIT=dovecot.service"
        ];
        labels.type = "syslog";
      }
      {
        source = "file";
        filenames = [
          "/var/log/nginx/access.log"
          "/var/log/nginx/error.log"
        ];
        labels.type = "nginx";
      }
    ];
  };
  asgard.security.acmeDane = {
    enable = true;
    domain = "ratatosk.openmailbox.nl";
  };
}

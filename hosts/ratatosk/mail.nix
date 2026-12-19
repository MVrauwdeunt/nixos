# hosts/ratatosk/mail.nix

{ config, ... }:

let
  mailDomain = "openmailbox.nl";
  mailHost = "ratatosk.openmailbox.nl";
in
{
  mailserver = {
    enable = true;
    stateVersion = 5;

    fqdn = mailHost;

    domains = [
      mailDomain
    ];

    systemContact = "postmaster@openmailbox.nl";

    x509.useACMEHost = mailHost;

    listeners.submission.enable = true;
    openFirewall = true;

    accounts = {
      "m.vrauwdeunt@openmailbox.nl" = {
        passwordFile =
          config.sops.secrets."ratatosk/mail/m-vrauwdeunt-password".path;

        catchAll = [
          "openmailbox.nl"
        ];

        aliases = [
          "postmaster@openmailbox.nl"
          "abuse@openmailbox.nl"
        ];
      };

      "zanbee@openmailbox.nl" = {
        passwordFile =
          config.sops.secrets."ratatosk/mail/zanbee-password".path;
      };

      "dmarc@openmailbox.nl" = {
        passwordFile =
          config.sops.secrets."sif/parse-dmarc/imap-password".path;
      };

      "reports@openmailbox.nl" = {
        passwordFile =
          config.sops.secrets."sif/parse-dmarc/imap-password".path;
      };

      "paperless@openmailbox.nl" = {
        passwordFile =
          config.sops.secrets."ratatosk/mail/paperless-password".path;
      };

      "authelia@openmailbox.nl" = {
        passwordFile =
          config.sops.secrets."ratatosk/mail/authelia-password".path;

        sendOnly = true;
      };
    };

    dkim = {
      enable = true;

      domains."openmailbox.nl".selectors."ratatosk-2026" = {
        keyType = "rsa";
        keyLength = 2048;
      };
    };

    # Outbound email security reporting
    dmarcReporting.enable = true;
    tlsrpt.enable = true;

    virusScanning = false;
  };
}
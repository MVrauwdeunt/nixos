# hosts/ratatosk/nginx.nix

{ ... }:

let
  mailHost = "ratatosk.openmailbox.nl";
in
{
  security.acme = {
    # Preserve the certificate key for DANE TLSA records.
    certs.${mailHost}.extraLegoRenewFlags = [ "--reuse-key" ];
    acceptTerms = true;
    defaults.email = "postmaster@openmailbox.nl";
  };

  services.nginx = {
    enable = true;

    virtualHosts.${mailHost} = {
      enableACME = true;
    };
  };
}
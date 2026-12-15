{ pkgs, ... }:

let
  domain = "openmailbox.nl";
  mailHost = "ratatosk.${domain}";

  policy = pkgs.writeText "mta-sts.txt" ''
    version: STSv1
    mode: testing
    mx: ${mailHost}
    max_age: 86400
  '';
in
{
  services.nginx.virtualHosts."mta-sts.${domain}" = {
    enableACME = true;
    forceSSL = true;

    locations."= /.well-known/mta-sts.txt" = {
      alias = policy;

      extraConfig = ''
        default_type text/plain;
      '';
    };

    locations."/" = {
      return = "404";
    };
  };
}

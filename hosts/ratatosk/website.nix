{ pkgs, ... }:

let
  domain = "openmailbox.nl";

  webRoot = pkgs.runCommand "openmailbox-website" { } ''
    mkdir -p "$out/.well-known"
    cp ${./website/index.html} "$out/index.html"
    cp ${./website/style.css} "$out/style.css"
    cp ${./website/nixos.svg} "$out/nixos.svg"
    cp ${./website/internetnl-website.svg} "$out/internetnl-website.svg"
    cp ${./website/internetnl-email.svg} "$out/internetnl-email.svg"
    cp ${./website/bimi.svg} "$out/bimi.svg"

    cat > "$out/.well-known/security.txt" <<'SECURITY'
Contact: mailto:postmaster@openmailbox.nl
Expires: 2027-12-01T00:00:00Z
Preferred-Languages: en, nl
Canonical: https://openmailbox.nl/.well-known/security.txt
SECURITY
  '';
in
{
  services.nginx.virtualHosts.${domain} = {
    enableACME = true;
    forceSSL = true;
    root = webRoot;

    extraConfig = ''
      # Disable compression for the static website.
      gzip off;

      # Apply security headers to this virtual host only.
      add_header Strict-Transport-Security "max-age=31536000" always;
      add_header X-Content-Type-Options "nosniff" always;
      add_header X-Frame-Options "DENY" always;
      add_header Referrer-Policy "no-referrer" always;
      add_header Content-Security-Policy "default-src 'none'; style-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'" always;
      add_header Permissions-Policy "camera=(), microphone=(), geolocation=()" always;
    '';

    locations."/" = {
      extraConfig = ''
        index index.html;
        try_files $uri $uri/ =404;
      '';
    };

    locations."= /.well-known/security.txt" = {
      extraConfig = ''
        default_type text/plain;
        try_files $uri =404;
      '';
    };
  };
}

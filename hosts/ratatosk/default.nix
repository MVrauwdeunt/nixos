# hosts/ratatosk/default.nix

{ inputs, ... }:

{
  imports = [
    ../../modules/users/zanbee
    inputs.nixos-mailserver.nixosModules.default

    ./network.nix
    ./mail.nix
    ./dmarc-report-viewer.nix
    ../../modules/tailscale-services.nix
    ./dns.nix
    ./nginx.nix
    ./website.nix
    ./mta-sts.nix
    ./sops.nix
    ./services.nix
    ./nextcloud.nix
    ./automx.nix
    ./security.nix
  ];

  nix.settings.trusted-users = [
    "root"
  ];
}
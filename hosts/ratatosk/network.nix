# hosts/ratatosk/network.nix

{ lib, ... }:

{
  # The primary WAN interface is ens3, with enp0s3 as an alternative name.
  # systemd-networkd matches the alternative name.
  systemd.network.networks."10-wan" = {
    matchConfig.Name = lib.mkForce "enp0s3";

    address = [
      "2a01:4f8:c2c:f65c::1/64"
    ];

    routes = [
      {
        Gateway = "fe80::1";
      }
    ];
  };

  networking.firewall.allowedTCPPorts = [
    80
    443
  ];
  # Restrict SSH access to the private management network.
  services.openssh.openFirewall = false;
  networking.firewall.interfaces.tailscale0.allowedTCPPorts = [ 22 ];
}

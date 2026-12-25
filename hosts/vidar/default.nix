{ lib, ... }:

{
  imports = [
    ./hardware.nix
    ./gaming-profiles.nix
    ../../modules/users/zanbee
  ];

  networking.useDHCP = true;

  services.qemuGuest.enable = lib.mkForce false;

  services.tailscale = {
    enable = true;
    openFirewall = true;
  };

  my.vidar.gaming.enable = false;

  system.stateVersion = lib.mkForce "26.11";
}

{ pkgs, ... }:

{
  networking.interfaces.enp0s25.wakeOnLan.enable = true;

  environment.systemPackages = [
    pkgs.ethtool
  ];
}

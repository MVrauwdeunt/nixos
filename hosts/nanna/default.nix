{ lib, modulesPath, ... }:

{
  imports = [
    ./hardware.nix
    ./apps.nix
    ./services.nix

    ../../modules/users/zanbee

    (modulesPath + "/profiles/minimal.nix")
  ];

  networking.useDHCP = true;


  # Disable virtual machine services on bare metal
  services.qemuGuest.enable = lib.mkForce false;

  # Keep the system lightweight
  documentation.enable = lib.mkForce false;

  # Storage maintenance
  nix.gc = {
    automatic = true;
    dates = "weekly";
    options = "--delete-older-than 14d";
  };

  nix.optimise.automatic = true;

  system.stateVersion = lib.mkForce "26.11";
}

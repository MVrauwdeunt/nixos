{ lib, ... }:

{
  imports = [
    ./hardware.nix
    ./tailscale.nix
    ./wol.nix
    ./gpu.nix
    ./desktop.nix
    ./kiosk.nix
    ./headless.nix
    ./resolution.nix
    ./sunshine.nix
    ./game-applications.nix
    ./application-lifecycle.nix
    ./monitoring.nix
    ./session-manager.nix
    ./game-processes.nix
    ./game-pause.nix
    ./steam.nix
    ./game-storage.nix
    ./gaming-profiles.nix
    ../../modules/users/zanbee
  ];

  networking.useDHCP = true;

  services.qemuGuest.enable = lib.mkForce false;


  my.vidar.gaming.enable = false;

  system.stateVersion = lib.mkForce "26.11";
}

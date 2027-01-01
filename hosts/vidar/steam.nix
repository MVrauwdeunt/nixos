{ pkgs, ... }:

{
  programs.gamemode.enable = true;

  users.users.gaming.extraGroups = [ "gamemode" ];

  programs.steam = {
    enable = true;

    extraCompatPackages = [
      pkgs.proton-ge-bin
    ];

    protontricks.enable = true;

    remotePlay.openFirewall = false;
    dedicatedServer.openFirewall = false;
    localNetworkGameTransfers.openFirewall = false;
  };

  hardware.graphics.enable32Bit = true;

  environment.systemPackages = with pkgs; [
    mangohud
  ];
}

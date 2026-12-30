{ config, pkgs, ... }:

{
  nixpkgs.config.allowUnfree = true;

  hardware.graphics = {
    enable = true;

    extraPackages = with pkgs; [
      intel-vaapi-driver
    ];
  };

  services.xserver.videoDrivers = [ "nvidia" ];

  hardware.nvidia = {
    open = false;

    package =
      config.boot.kernelPackages.nvidiaPackages.legacy_580;

    modesetting.enable = true;
  };

  boot.kernelModules = [ "nvidia_uvm" ];

  users.users.zanbee.extraGroups = [
    "video"
    "render"
  ];

  environment.systemPackages = with pkgs; [
    pciutils
    libva-utils
    ffmpeg-full
  ];
}

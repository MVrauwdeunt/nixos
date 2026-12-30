{ lib, pkgs, ... }:

{
  # Disable the XFCE screensaver and screen locker.
  services.xserver.desktopManager.xfce.enableScreensaver = false;

  # Prevent XFCE from managing display power and idle suspend.
  environment.xfce.excludePackages = [
    pkgs.xfce4-power-manager
  ];

  # Disable X11 screen blanking and DPMS.
  services.xserver.displayManager.setupCommands = lib.mkAfter ''
    ${pkgs.xset}/bin/xset s off
    ${pkgs.xset}/bin/xset s noblank
    ${pkgs.xset}/bin/xset -dpms
  '';
}

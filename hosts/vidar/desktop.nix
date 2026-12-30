{ pkgs, ... }:

{
  services.xserver = {
    enable = true;

    displayManager.lightdm.enable = true;
    desktopManager.xfce.enable = true;
  };

  hardware.graphics.enable32Bit = true;

  hardware.nvidia.prime = {
    intelBusId = "PCI:0:2:0";
    nvidiaBusId = "PCI:1:0:0";

    offload = {
      enable = true;
      enableOffloadCmd = true;
    };
  };

  users.users.gaming = {
    isNormalUser = true;
    description = "Vidar gaming session";
    extraGroups = [ "video" "render" "uinput" ];
  };

  services.displayManager = {
    defaultSession = "xfce";

    autoLogin = {
      enable = true;
      user = "gaming";
    };
  };

  environment.systemPackages = with pkgs; [
    mesa-demos
    vulkan-tools
  ];
}

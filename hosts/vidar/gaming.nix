{ config, pkgs, ... }:

{
  nixpkgs.config.allowUnfree = true;

  hardware.graphics = {
    enable = true;
    enable32Bit = true;

    extraPackages = with pkgs; [
      intel-vaapi-driver
    ];
  };

  services.xserver = {
    enable = true;
    videoDrivers = [ "nvidia" ];

    displayManager.lightdm.enable = true;
    desktopManager.xfce.enable = true;
  };

  hardware.nvidia = {
    open = false;

    package =
      config.boot.kernelPackages.nvidiaPackages.legacy_580;

    modesetting.enable = true;

    prime = {
      intelBusId = "PCI:0:2:0";
      nvidiaBusId = "PCI:1:0:0";

      offload = {
        enable = true;
        enableOffloadCmd = true;
      };
    };
  };

  users.users.gaming = {
    isNormalUser = true;
    description = "Vidar gaming session";
    extraGroups = [ "video" "render" "uinput" ];
  };

  hardware.uinput.enable = true;

  services.displayManager = {
    defaultSession = "xfce";

    autoLogin = {
      enable = true;
      user = "gaming";
    };
  };

  security.rtkit.enable = true;

  services.pipewire = {
    enable = true;
    alsa.enable = true;
    alsa.support32Bit = true;
    pulse.enable = true;
  };

  programs.steam.enable = true;

  environment.systemPackages = with pkgs; [
    libva-utils
    mesa-demos
    pciutils
    vulkan-tools
  ];

  services.sunshine = {
    enable = true;
    autoStart = true;
    capSysAdmin = false;
    openFirewall = false;

    settings = {
      sunshine_name = "Vidar";
      capture = "x11";
      origin_web_ui_allowed = "pc";
      hevc_mode = 1;
      av1_mode = 1;
    };
  };

  systemd.user.services.sunshine.unitConfig.ConditionUser = "gaming";

  networking.nftables.enable = true;

  networking.firewall.extraInputRules = ''
    ip saddr 192.168.178.0/24 tcp dport { 47984, 47989, 48010 } accept
    ip saddr 192.168.178.0/24 udp dport { 47998, 47999, 48000, 48002, 48010 } accept
  '';

  networking.firewall.interfaces.tailscale0 = {
    allowedTCPPorts = [ 47984 47989 48010 ];
    allowedUDPPorts = [ 47998 47999 48000 48002 48010 ];
  };
}

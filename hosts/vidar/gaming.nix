{ config, pkgs, ... }:

{





  hardware.uinput.enable = true;


  security.rtkit.enable = true;

  services.pipewire = {
    enable = true;
    alsa.enable = true;
    alsa.support32Bit = true;
    pulse.enable = true;
  };

  programs.steam.enable = true;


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

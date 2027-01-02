{ pkgs, ... }:

{
  services.sunshine = {
    enable = true;
    autoStart = true;
    capSysAdmin = true;
    openFirewall = false;

    applications.apps = [
      {
        name = "Desktop";
        image-path = "desktop.png";
      }
      {
        name = "Steam Big Picture";
        detached = [
          "setsid /run/current-system/sw/bin/gamemoderun /run/current-system/sw/bin/nvidia-offload /run/current-system/sw/bin/steam -bigpicture"
        ];
        image-path = "steam.png";
      }
    ];

    settings = {
      sunshine_name = "Vidar";
      gamepad = "ds5";

      capture = "kms";
      encoder = "vaapi";
      adapter_name = "/dev/dri/by-path/pci-0000:00:02.0-render";

      hevc_mode = 1;
      av1_mode = 1;

      origin_web_ui_allowed = "pc";
      csrf_allowed_origins = "https://sunshine.fiordland-gar.ts.net";
    };
  };

  # Only run Sunshine in the gaming session.
  systemd.user.services.sunshine.unitConfig.ConditionUser = "gaming";

  # Expose NVIDIA driver libraries for NVENC.
  systemd.user.services.sunshine.environment.LD_LIBRARY_PATH =
    "/run/opengl-driver/lib";

  # Ensure Sunshine has access to the gaming X11 session.
  systemd.user.services.sunshine.environment = {
    DISPLAY = ":0";
    XAUTHORITY = "/home/gaming/.Xauthority";
  };

  # Wait until the headless HDMI output has an active mode.
  systemd.user.services.sunshine.serviceConfig.ExecStartPre = [
    (pkgs.writeShellScript "vidar-sunshine-wait-display" ''
      set -o pipefail

      for attempt in {1..30}; do
        if ${pkgs.coreutils}/bin/timeout 2 \
          ${pkgs.xrandr}/bin/xrandr --current 2>/dev/null |
          ${pkgs.gawk}/bin/awk \
            '$1 ~ /^HDMI-[0-9]+$/ && $2 == "connected" && $0 ~ /[0-9]+x[0-9]+\+/ {ready=1} END {exit !ready}'; then
          echo "Vidar display ready"
          exit 0
        fi
        ${pkgs.coreutils}/bin/sleep 1
      done
      echo "Vidar display not ready" >&2
      exit 1
    '')
  ];
  systemd.user.services.sunshine.serviceConfig.TimeoutStartSec = "100s";

  hardware.uinput.enable = true;

  # Allow virtual DualSense controllers through UHID.
  boot.kernelModules = [ "uhid" ];

  services.udev.extraRules = ''
    KERNEL=="uhid", GROUP:="uinput", MODE:="0660", OPTIONS+="static_node=uhid"
  '';

  security.rtkit.enable = true;

  services.pipewire = {
    enable = true;
    alsa.enable = true;
    alsa.support32Bit = true;
    pulse.enable = true;
  };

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

{ lib, pkgs, ... }:

let
  setupHeadless = pkgs.writeShellScript "vidar-headless-display" ''
    set -eu

    XRANDR="${pkgs.xrandr}/bin/xrandr"
    INTEL_PCI="/sys/bus/pci/devices/0000:00:02.0"

    find_output() {
      "$XRANDR" --query |
        ${pkgs.gawk}/bin/awk \
          '$1 ~ /^HDMI-[0-9]+$/ && $2 == "connected" {print $1; exit}'
    }

    output="$(find_output)"

    if [ -z "$output" ]; then
      for status in "$INTEL_PCI"/drm/card*/card*-HDMI-A-*/status; do
        [ -f "$status" ] || continue

        echo "Forcing Intel connector: $status"
        echo on-digital > "$status" || continue

        for attempt in {1..20}; do
          output="$(find_output)"
          [ -z "$output" ] || break
          sleep 0.25
        done

        [ -z "$output" ] || break
      done
    fi

    if [ -z "$output" ]; then
      echo "No Intel HDMI output available" >&2
      exit 1
    fi

    echo "Configuring headless display on $output"

    "$XRANDR" --newmode "1920x1080_60" \
      148.50 1920 2008 2052 2200 \
      1080 1084 1089 1125 +HSync +VSync \
      2>/dev/null || true

    "$XRANDR" --addmode "$output" "1920x1080_60"
    "$XRANDR" --output "$output" \
      --mode "1920x1080_60" --primary

    "$XRANDR" --current
  '';
in
{
  services.xserver.autorun = true;

  environment.systemPackages = [ pkgs.xrandr ];

  services.xserver.displayManager.setupCommands = lib.mkAfter ''
    ${setupHeadless} || echo "Vidar headless setup failed" >&2
  '';
}

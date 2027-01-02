{ pkgs, ... }:

let
  resolutionScript = pkgs.writeShellScript "vidar-resolution" ''
    export DISPLAY="''${DISPLAY:-:0}"
    export XAUTHORITY="''${XAUTHORITY:-/home/gaming/.Xauthority}"

    XRANDR="${pkgs.xrandr}/bin/xrandr"

    log() {
      ${pkgs.util-linux}/bin/logger -t vidar-resolution "$@" || true
    }

    output=$("$XRANDR" --query |
      ${pkgs.gawk}/bin/awk \
        '$1 ~ /^HDMI-[0-9]+$/ && $2 == "connected" {print $1; exit}')

    if [ -z "$output" ]; then
      log "Geen HDMI-output gevonden"
      exit 0
    fi

    mode="1920x1080_60"

    if [ "''${1:-}" = "start" ]; then
      case "''${SUNSHINE_CLIENT_WIDTH:-}x''${SUNSHINE_CLIENT_HEIGHT:-}" in
        1280x720)
          mode="1280x720_60"

          "$XRANDR" --newmode "$mode" \
            74.25 1280 1390 1430 1650 \
            720 725 730 750 +HSync +VSync \
            2>/dev/null || true

          "$XRANDR" --addmode "$output" "$mode" \
            2>/dev/null || true
          ;;
        1920x1080)
          mode="1920x1080_60"
          ;;
        *)
          log "Onbekende resolutie, fallback naar 1080p"
          ;;
      esac
    fi

    if "$XRANDR" --output "$output" --mode "$mode"; then
      log "Display $output ingesteld op $mode"
    else
      log "Resolutiewissel mislukt, fallback naar 1080p"
      "$XRANDR" --output "$output" --mode "1920x1080_60" || true
    fi

    exit 0
  '';
in
{
  services.sunshine.settings.global_prep_cmd = builtins.toJSON [
    {
      do = "${resolutionScript} start";
      undo = "${resolutionScript} reset";
    }
  ];
}

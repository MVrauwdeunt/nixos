{ ... }:

{
  imports = [
    ../../modules/containers/hyperion.nix
  ];

  virtualisation = {
    podman = {
      enable = true;
      dockerCompat = false;
    };

    oci-containers.backend = "podman";
  };

  apps.hyperion = {
    enable = true;
    openFirewall = true;

    captureDevice =
      "/dev/v4l/by-id/usb-MACROSILICON_USB_Video-video-index0";
  };
}

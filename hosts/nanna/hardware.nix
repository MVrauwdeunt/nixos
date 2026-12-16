{ modulesPath, ... }:

{
  imports = [
    (modulesPath + "/installer/sd-card/sd-image-aarch64.nix")
  ];

  boot.loader.generic-extlinux-compatible = {
    enable = true;
    configurationLimit = 3;
  };

  boot.kernelModules = [
    "uvcvideo"
  ];

  zramSwap.enable = true;
}

{ config, lib, ... }:

{
  options.my.vidar.gaming.enable =
    lib.mkEnableOption "Vidar gaming profiles";

  config = lib.mkIf config.my.vidar.gaming.enable {

    specialisation.nvenc.configuration = {
      imports = [ ./gaming.nix ];

      services.sunshine.settings.encoder = "nvenc";
    };

    specialisation.quicksync.configuration = {
      imports = [ ./gaming.nix ];

      services.sunshine.settings = {
        encoder = "vaapi";
        adapter_name =
          "/dev/dri/by-path/pci-0000:00:02.0-render";
      };
    };
  };
}

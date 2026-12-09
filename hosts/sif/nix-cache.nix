{ ... }:

{
  imports = [
    ../../modules/services/nix-binary-cache.nix
  ];

  my.nixBinaryCache = {
    enable = true;
    mountPoint = "/srv/nix-cache";
    port = 8091;
  };
}

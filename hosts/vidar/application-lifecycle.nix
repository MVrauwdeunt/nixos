{ lib, pkgs, ... }:

let
  launcher = pkgs.writeShellScriptBin "vidar-application" ''
    export PATH=${lib.makeBinPath [
      pkgs.systemd
      pkgs.procps
      pkgs.wmctrl
      pkgs.util-linux
    ]}:$PATH

    exec ${pkgs.python3}/bin/python3 \
      ${./scripts/application-lifecycle.py} "$@"
  '';

in
{
  environment.systemPackages = [
    launcher
  ];
}

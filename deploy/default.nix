{ self, deploy-rs, ... }:

let
  mkNode = name: hostname:
    let
      host = self.nixosConfigurations.${name};
      system = host.pkgs.stdenv.hostPlatform.system;
    in
    {
      inherit hostname;

      sshUser = "deploy";

      profiles.system = {
        user = "root";
        path = deploy-rs.lib.${system}.activate.nixos host;
        magicRollback = false;
      };
    };
in
{
  nodes = {
    sif = mkNode "sif" "192.168.100.150";
    bifrost = mkNode "bifrost" "bifrost.fiordland-gar.ts.net";
    ratatosk = mkNode "ratatosk" "ratatosk.fiordland-gar.ts.net";
    mimir = mkNode "mimir" "192.168.178.240";
    saga = mkNode "saga" "192.168.178.250";
    vili = mkNode "vili" "100.78.198.109";
    nanna = mkNode "nanna" "192.168.178.210";
    vidar = mkNode "vidar" "192.168.178.19";


    brokkr =
      let
        node = mkNode "brokkr" "192.168.60.10";
      in
      node // {
        sshUser = "zanbee";
        fastConnection = true;

        profiles.system = node.profiles.system // {
          magicRollback = true;
        };
      };
  };
}

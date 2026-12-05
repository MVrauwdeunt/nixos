
{ self, deploy-rs, system }:

{
  nodes = {
    sif = {
      hostname = "192.168.100.150";
      sshUser = "zanbee";
      profiles.system = {
        user = "root";
        path = deploy-rs.lib.${system}.activate.nixos self.nixosConfigurations.sif;
        magicRollback = false;
      };
    };

    bifrost = {
      hostname = "bifrost.fiordland-gar.ts.net";
      sshUser = "zanbee";
      profiles.system = {
        user = "root";
        path = deploy-rs.lib.${system}.activate.nixos self.nixosConfigurations.bifrost;
        magicRollback = false;
      };
    };

    ratatosk = {
      hostname = "ratatosk.fiordland-gar.ts.net";
      sshUser = "zanbee";
      profiles.system = {
        user = "root";
        path = deploy-rs.lib.${system}.activate.nixos self.nixosConfigurations.ratatosk;
        magicRollback = false;
      };
    };

    mimir = {
      hostname = "192.168.178.240";
      sshUser = "zanbee";
      profiles.system = {
        user = "root";
        path = deploy-rs.lib.${system}.activate.nixos self.nixosConfigurations.mimir;
        magicRollback = false;
      };
    };

    saga = {
      hostname = "192.168.178.250";
      sshUser = "zanbee";
      profiles.system = {
        user = "root";
        path = deploy-rs.lib.${system}.activate.nixos self.nixosConfigurations.saga;
        magicRollback = false;
      };
    };

    vili = {
      hostname = "100.78.198.109";
      sshUser = "zanbee";
      profiles.system = {
        user = "root";
        path = deploy-rs.lib.${system}.activate.nixos self.nixosConfigurations.vili;
        magicRollback = false;
      };
    };

    brokkr = {
      hostname = "192.168.60.10";
      sshUser = "zanbee";

      # Transfer the closure directly from the deployment workstation.
      fastConnection = true;

      profiles.system = {
        user = "root";
        path = deploy-rs.lib.${system}.activate.nixos self.nixosConfigurations.brokkr;
        magicRollback = true;
      };
    };
  };
}

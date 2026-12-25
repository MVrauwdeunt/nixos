
{
  description = "Declarative NixOS configuration managed via flakes";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.11";
    nixpkgs-unstable.url = "github:NixOS/nixpkgs/nixos-unstable";
    disko.url = "github:nix-community/disko";
    sops-nix.url = "github:Mic92/sops-nix";

    deploy-rs = {
      url = "github:serokell/deploy-rs";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    hermes-agent.url = "github:NousResearch/hermes-agent";
    pfsense-mcp.url = "github:abl030/pfsense-mcp";

    honcho = {
      url = "github:plastic-labs/honcho";
      flake = false;
    };

    hermes-official-plugins = {
      url = "github:NousResearch/hermes-official-plugins";
      flake = false;
    };

    # Mailserver
    nixos-mailserver = {
      url = "gitlab:simple-nixos-mailserver/nixos-mailserver/nixos-26.11";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    # Home Manager
    home-manager.url = "github:nix-community/home-manager/release-26.11";
    home-manager.inputs.nixpkgs.follows = "nixpkgs";
  };

  outputs =
    inputs@{
      self,
      nixpkgs,
      nixpkgs-unstable,
      disko,
      sops-nix,
      home-manager,
      deploy-rs,
      hermes-agent,
      ...
    }:
    let
      inherit (nixpkgs) lib;
      system = "x86_64-linux";

      hosts = [

        {
          name = "nanna";
          platform = "raspberry-pi";
          firmware = "uboot";
          disk = "/dev/mmcblk0";
          system = "aarch64-linux";
          useDisko = false;
          
        }

        {
          name = "vidar";
          platform = "bare-metal";
          firmware = "uefi";
          disk = "/dev/disk/by-id/ata-Samsung_SSD_850_EVO_250GB_S21PNXBGA99812Z";
          useDisko = true;
          isolated = true;
        }

        {
          name = "bifrost";
          platform = "hetzner";
          firmware = "bios";
          disk = "/dev/sda";
          useDisko = false;
        }

        {
          name = "sif";
          platform = "proxmox";
          firmware = "bios";
          disk = "/dev/sda";
          useDisko = false;
        }

        {
          name = "mimir";
          platform = "proxmox";
          firmware = "bios";
          disk = "/dev/sda";
          useDisko = false;
        }

        {
          name = "vili";
          platform = "proxmox";
          firmware = "bios";
          disk = "/dev/sda";
          useDisko = false;
        }

        {
          name = "saga";
          platform = "proxmox";
          firmware = "bios";
          disk = "/dev/sda";
          useDisko = false;
        }

        {
          name = "ratatosk";
          platform = "hetzner";
          firmware = "bios";
          disk = "/dev/sda";
          useDisko = true;
        }

        {
          name = "vm";
          platform = "qemu";
          firmware = "uefi";
          disk = "/dev/vda";
          useDisko = false;
        }

        {
          name = "brokkr";
          platform = "proxmox";
          firmware = "uefi";
          disk = "/dev/sda";
          useDisko = true;
          isolated = true;
        }

        {
          name = "proxmox-vm";
          platform = "proxmox";
          firmware = "uefi";
          disk = "/dev/vda";
          useDisko = true;
        }
      ];

      mkHost =
        {
          name,
          platform,
          firmware,
          disk,
          useDisko ? false,
          isolated ? false,
          system ? "x86_64-linux",
        }:
        lib.nameValuePair name (
          lib.nixosSystem {
            inherit system;

            specialArgs = {
              inherit inputs;
            };

            modules =
              [
                home-manager.nixosModules.home-manager

                ./modules/base.nix
                ./modules/packages.nix
                ./modules/ssh-hardened.nix
                ./modules/just

                (
                  if platform == "hetzner" then
                    ./modules/network/hetzner-cloud.nix
                  else if platform == "proxmox" then
                    ./modules/network/proxmox-bridge.nix
                  else
                    { }
                )

                {
                  networking.hostName = name;
                }

                (./hosts + "/${name}/default.nix")
              ]

              # Shared infrastructure services.
              # Excluded from isolated hosts.
              ++ lib.optionals (!isolated) [
                sops-nix.nixosModules.sops
                ./modules/sops.nix
                ./modules/tailscale.nix
                ./modules/services/beszel-agent.nix
              ]

              ++ lib.optionals (builtins.elem name [ "ratatosk" "bifrost" "sif" "mimir" "saga" "vili" "nanna" "vidar" ]) [
                ./modules/users/deploy
                {
                  my.users.deploy.authorizedKeys = [
                    "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIEtL4ZVC5joNeUe4VRty/d+Q/VToWz4cb/D/Dr1i2UwO asgard-deploy"
                  ];
                }
              ]

              ++ lib.optionals useDisko [
                disko.nixosModules.disko

                (
                  if firmware == "uefi" then
                    ./modules/disko/disko-uefi-ext4.nix
                  else
                    ./modules/disko/disko-bios-ext4.nix
                )

                {
                  disko.devices.disk.main.device = disk;
                }
              ];
          }
        );

      nixosConfigurations =
        (lib.listToAttrs (map mkHost hosts))
        // {
          installer = lib.nixosSystem {
            inherit system;

            specialArgs = {
              inherit inputs sops-nix nixpkgs;
            };

            modules = [
              ./hosts/installer/default.nix
            ];
          };
        };

      deploy = import ./deploy {
        inherit self deploy-rs system;
      };
    in
    {
      inherit nixosConfigurations deploy;

      checks =
        builtins.mapAttrs
          (_system: deployLib: deployLib.deployChecks self.deploy)
          deploy-rs.lib;
    };
}

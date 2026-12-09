{ config, lib, ... }:

let
  cfg = config.apps.parse-dmarc;
in
{
  imports = [
    (import ./common.nix {
      name = "parse-dmarc";
      inherit (cfg) image;

      port = 18081;
      containerPort = 8080;
      bindAddress = "127.0.0.1";

      dataDir = "/var/lib/parse-dmarc";
      configMount = "/data";

      tailscaleDefault = true;

      directoryMode = "0700";
      directoryOwner = "65532";
      directoryGroup = "65532";

      usePuidPgid = false;
      disableHealthcheck = false;

      environment = {
        IMAP_HOST = "ratatosk.openmailbox.nl";
        IMAP_PORT = "993";
        IMAP_USE_TLS = "true";
        IMAP_USERNAME = "dmarc@openmailbox.nl";

        SERVER_HOST = "0.0.0.0";
        SERVER_PORT = "8080";

        DATABASE_PATH = "/data/parse-dmarc.db";
      };

      extraOptions = [
        "--security-opt=no-new-privileges"
        "--add-host=ratatosk.openmailbox.nl:100.70.254.107"
      ];
    })
  ];

  options.apps.parse-dmarc.image = lib.mkOption {
    type = lib.types.str;
    default = "docker.io/meysam81/parse-dmarc:v1.6.0@sha256:0f45bde270ed2005ae089331cd12039ae7aa2b2444c739da1b1a37685f0e3f9d";
    description = "Parse DMARC container image.";
  };

  config = lib.mkIf cfg.enable {
    sops.secrets."sif/parse-dmarc/imap-password" = {
      sopsFile = ../../secrets.yaml;
    };

    sops.templates."parse-dmarc.env" = {
      mode = "0400";

      content = ''
        IMAP_PASSWORD=${config.sops.placeholder."sif/parse-dmarc/imap-password"}
      '';
    };

    virtualisation.oci-containers.containers.parse-dmarc = {
      environmentFiles = [
        config.sops.templates."parse-dmarc.env".path
      ];
    };
  };
}

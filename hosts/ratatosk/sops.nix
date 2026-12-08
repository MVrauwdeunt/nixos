# hosts/ratatosk/sops.nix

{ lib, ... }:

{
  sops.age.sshKeyPaths = lib.mkForce [ ];
  sops.secrets."sif/parse-dmarc/imap-password" = { };
  sops.secrets."ratatosk/mail/m-vrauwdeunt-password" = { };
  sops.secrets."ratatosk/mail/paperless-password" = { };
  sops.secrets."ratatosk/mail/authelia-password" = { };
  sops.secrets."ratatosk/mail/zanbee-password" = { };
  sops.secrets."ratatosk/nextcloud/admin-password" = {
   owner = "nextcloud";
  };
}
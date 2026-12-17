
{ lib, ... }:
{

  # SSH policy comes from modules/ssh-hardened.nix.
  services.openssh.enable = true;
  services.openssh.openFirewall = true;

  # Split DNS for Podman containers.
  services.resolved.settings.Resolve.DNSStubListenerExtra = "10.88.0.1";

  system.stateVersion = lib.mkForce "25.11";
}

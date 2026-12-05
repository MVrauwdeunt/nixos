{ lib, ... }:

{
  apps.beszel-agent = {
    enable = true;
    sshOnly = true;
  };

  # Use the restricted tailnet access policy.
  my.tailscale.tags = [ "ratatosk" ];

  services.tailscale.useRoutingFeatures =
    lib.mkForce "client";
}

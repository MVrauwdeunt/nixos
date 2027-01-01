{ config, lib, ... }:

{
  apps.beszel-agent.enable = true;
  apps.beszel-agent.sshOnly = true;

  # Use the NVIDIA utilities from Vidar's installed driver.
  systemd.services.beszel-agent.path = [
    (lib.getBin config.hardware.nvidia.package)
  ];
}

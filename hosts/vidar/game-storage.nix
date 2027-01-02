{
  boot.supportedFilesystems = [ "nfs" ];

  fileSystems."/mnt/games" = {
    device = "192.168.100.200:/mnt/Volume2/games";
    fsType = "nfs";

    options = [
      "vers=4.1"
      "proto=tcp"
      "hard"
      "nosuid"
      "nodev"
      "noatime"
      "_netdev"
      "nofail"
      "noauto"
      "x-systemd.automount"
      "x-systemd.mount-timeout=15s"
    ];
  };
}

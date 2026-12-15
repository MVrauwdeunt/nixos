{ ... }:

{
  apps.overlook.extraSources = {
    gatus = [
      {
        url = "https://gatus.fiordland-gar.ts.net";
        threshold = 3;

        areas = {
          SIF = "network";
          SAGA = "apps";
          MIMIR = "apps";
          VILI = "apps";
          BIFROST = "network";
          RATATOSK = "network";
        };
      }
    ];
  };
}

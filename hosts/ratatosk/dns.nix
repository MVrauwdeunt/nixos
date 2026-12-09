{
  services.resolved.enable = false;

  networking.resolvconf.extraConfig = ''
    search_domains="fiordland-gar.ts.net"
  '';

  networking.search = [
    "fiordland-gar.ts.net"
  ];

  services.unbound = {
    enable = true;
    enableRootTrustAnchor = true;
    resolveLocalQueries = true;

    settings = {
      server = {
        interface = [
          "127.0.0.1"
          "::1"
        ];

        access-control = [
          "127.0.0.0/8 allow"
          "::1 allow"
        ];

        prefetch = true;
        prefetch-key = true;
        qname-minimisation = true;
        hide-identity = true;
        hide-version = true;

        # MagicDNS records are not DNSSEC signed.
        domain-insecure = [
          "fiordland-gar.ts.net."
        ];
      };

      # Forward tailnet queries to the local Tailscale resolver.
      forward-zone = [
        {
          name = "fiordland-gar.ts.net.";
          forward-addr = "100.100.100.100";
          forward-first = false;
        }
      ];
    };
  };
}

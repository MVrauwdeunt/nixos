{
  services.resolved.enable = false;

  services.unbound = {
    enable = true;
    enableRootTrustAnchor = true;
    resolveLocalQueries = true;

    settings.server = {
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
    };
  };
}

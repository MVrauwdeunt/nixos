{ config, lib, pkgs, ... }:

let
  cfg = config.asgard.security.acmeDane;

  stateDir = "/var/lib/acme-dane/${cfg.domain}";
  keyFile = "${stateDir}/key.pem";
  csrFile = "${stateDir}/request.csr";
  nextKeyFile = "${stateDir}/next-key.pem";

  prepareService = "asgard-acme-dane-prepare";
  acmeService = "acme-order-renew-${cfg.domain}";
in
{
  options.asgard.security.acmeDane = {
    enable = lib.mkEnableOption
      "Persistent ACME certificate keys for DANE";

    prepareRolloverKey = lib.mkEnableOption
      "Preparation of a standby DANE rollover key";

    domain = lib.mkOption {
      type = lib.types.str;
      description = "Certificate domain protected by DANE.";
    };
  };

  config = lib.mkIf cfg.enable {
    security.acme.certs.${cfg.domain} = {
      csr = csrFile;
      csrKey = keyFile;
    };

    systemd.tmpfiles.rules = [
      "d /var/lib/acme-dane 0755 root root -"
      "d ${stateDir} 0700 acme acme -"
    ];

    systemd.services.${prepareService} = {
      description = "Prepare persistent ACME key and CSR for DANE";

      before = [
        "${acmeService}.service"
      ];

      path = [
        pkgs.openssl
        pkgs.coreutils
      ];

      serviceConfig = {
        Type = "oneshot";
        User = "acme";
        Group = "acme";
        UMask = "0077";

        NoNewPrivileges = true;
        PrivateTmp = true;
        PrivateDevices = true;
        ProtectHome = true;
        ProtectSystem = "strict";

        ReadWritePaths = [
          stateDir
        ];
      };

      script = ''
        set -euo pipefail

        # Never generate a replacement key automatically.
        if [ ! -s "${keyFile}" ]; then
          echo "Persistent DANE key is missing."
          echo "Restore the key before requesting a certificate."
          exit 1
        fi

        # Validate the persistent private key.
        openssl pkey \
          -in "${keyFile}" \
          -check -noout

        # Prepare a standby key without modifying the active key.
        ${lib.optionalString cfg.prepareRolloverKey ''
          if [ ! -e "${nextKeyFile}" ]; then
            nextTmp="$(mktemp "${stateDir}/next-key.XXXXXX")"
            trap 'rm -f "$nextTmp"' EXIT

            openssl genpkey \
              -algorithm EC \
              -pkeyopt ec_paramgen_curve:prime256v1 \
              -out "$nextTmp"

            openssl pkey -in "$nextTmp" -check -noout
            chmod 0600 "$nextTmp"
            mv -f "$nextTmp" "${nextKeyFile}"
            trap - EXIT
          fi

          openssl pkey -in "${nextKeyFile}" -check -noout

          nextHash="$(openssl pkey \
            -in "${nextKeyFile}" \
            -pubout -outform DER |
            openssl dgst -sha256 -r |
            cut -d ' ' -f 1)"

          echo "Standby DANE TLSA record: 3 1 1 $nextHash"
        ''}

        # Generate the CSR atomically.
        tmp="$(mktemp "${stateDir}/request.XXXXXX")"
        trap 'rm -f "$tmp"' EXIT

        openssl req -new -sha256 \
          -key "${keyFile}" \
          -out "$tmp" \
          -subj "/CN=${cfg.domain}" \
          -addext "subjectAltName=DNS:${cfg.domain}"

        openssl req \
          -in "$tmp" \
          -noout -verify

        # Verify that the CSR matches the persistent key.
        keyHash="$(openssl pkey \
          -in "${keyFile}" \
          -pubout -outform DER |
          openssl dgst -sha256)"

        csrHash="$(openssl req \
          -in "$tmp" \
          -pubkey -noout |
          openssl pkey -pubin -outform DER |
          openssl dgst -sha256)"

        if [ "$keyHash" != "$csrHash" ]; then
          echo "DANE key and CSR do not match."
          exit 1
        fi

        chmod 0600 "$tmp"
        mv -f "$tmp" "${csrFile}"

        echo "Persistent DANE key and CSR validated."
        echo "Public key fingerprint: $keyHash"
      '';
    };

    systemd.services.${acmeService} = {
      after = [
        "${prepareService}.service"
      ];

      requires = [
        "${prepareService}.service"
      ];

      serviceConfig.ReadOnlyPaths = [
        stateDir
      ];
    };
  };
}

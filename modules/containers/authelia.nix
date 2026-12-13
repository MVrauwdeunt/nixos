
# modules/containers/authelia.nix
{ config, lib, pkgs, ... }:

let
  cfg = config.apps.authelia;

  autheliaUid = 990;
  autheliaGid = 990;

  secret = name: config.sops.placeholder.${name};

  clientFiles =
    lib.optionals cfg.oidc.openWebui.enable [
      ./authelia-clients/open-webui.nix
    ]
    ++ lib.optionals cfg.oidc.actualBudget.enable [
      ./authelia-clients/actual-budget.nix
    ]
    ++ lib.optionals cfg.oidc.wallos.enable [
      ./authelia-clients/wallos.nix
    ]
    ++ lib.optionals cfg.oidc.forgejo.enable [
      ./authelia-clients/forgejo.nix
    ]
    ++ lib.optionals cfg.oidc.sextant.enable [
      ./authelia-clients/sextant.nix
    ];

  oidcClients =
    map (file: import file { inherit secret; }) clientFiles;

  clientYaml = lib.concatMapStringsSep "\n" (client:
    lib.concatMapStringsSep "\n"
      (line: "      ${line}")
      (lib.splitString "\n" (lib.removeSuffix "\n" client.yaml))
  ) oidcClients;

  userPasswordKey = name: user:
    if user.passwordKey != null
    then user.passwordKey
    else "authelia/users/${name}_password";

  usersYaml = lib.concatMapStringsSep "\n" (name:
    let
      user = cfg.users.${name};
      passwordKey = userPasswordKey name user;
      groups = lib.concatMapStringsSep ", "
        (group: builtins.toJSON group)
        user.groups;
    in ''
      ${name}:
        displayname: ${builtins.toJSON user.displayName}
        email: ${builtins.toJSON user.email}
        groups: [${groups}]
        password: "${secret passwordKey}"
    ''
  ) (builtins.attrNames cfg.users);

in
{
  options.apps.authelia = {
    enable = lib.mkEnableOption "Authelia (Podman)";

    image = lib.mkOption {
      type = lib.types.str;
      default = "ghcr.io/authelia/authelia:4.39.28@sha256:bd97cff4fcbf715b5ff1f9ae286afbe6033afce385302520b0368122d43a6f54";
      description = "Authelia container image";
    };

    hostPort = lib.mkOption {
      type = lib.types.port;
      default = 9091;
      description = "Authelia listening port";
    };

    dataDir = lib.mkOption {
      type = lib.types.str;
      default = "/var/lib/authelia";
      description = "Persistent Authelia data directory";
    };

    configDir = lib.mkOption {
      type = lib.types.str;
      default = "/etc/authelia";
      description = "Authelia configuration directory";
    };

    sops.file = lib.mkOption {
      type = lib.types.nullOr lib.types.path;
      default = null;
      description = "SOPS secrets file";
    };

    oidc = {
      enable = lib.mkEnableOption "Authelia OIDC provider";

      openWebui.enable =
        lib.mkEnableOption "Open WebUI OIDC client";

      actualBudget.enable =
        lib.mkEnableOption "Actual Budget OIDC client";

      wallos.enable =
        lib.mkEnableOption "Wallos OIDC client";

      forgejo.enable =
        lib.mkEnableOption "Forgejo OIDC client";

      sextant.enable =
        lib.mkEnableOption "Sextant OIDC client";
    };

    users = lib.mkOption {
      type = lib.types.attrsOf (
        lib.types.submodule {
          options = {
            displayName = lib.mkOption {
              type = lib.types.str;
            };

            email = lib.mkOption {
              type = lib.types.str;
            };

            groups = lib.mkOption {
              type = lib.types.listOf lib.types.str;
              default = [];
            };

            passwordKey = lib.mkOption {
              type = lib.types.nullOr lib.types.str;
              default = null;
            };
          };
        }
      );

      default = {};
    };

    cookie = {
      domain = lib.mkOption {
        type = lib.types.str;
        default = "gladsheimr.nl";
      };

      portalURL = lib.mkOption {
        type = lib.types.str;
        default = "https://auth.gladsheimr.nl";
      };

      redirectURL = lib.mkOption {
        type = lib.types.str;
        default = "https://auth.gladsheimr.nl";
      };

      name = lib.mkOption {
        type = lib.types.str;
        default = "authelia_session";
      };

      sameSite = lib.mkOption {
        type = lib.types.enum [
          "lax"
          "strict"
          "none"
        ];
        default = "lax";
      };

      expiration = lib.mkOption {
        type = lib.types.str;
        default = "1h";
      };

      inactivity = lib.mkOption {
        type = lib.types.str;
        default = "5m";
      };
    };
  };

  config = lib.mkIf cfg.enable {
    # Dedicated non-root identity
    users.groups.authelia = {
      gid = autheliaGid;
    };

    users.users.authelia = {
      isSystemUser = true;
      uid = autheliaUid;
      group = "authelia";
      home = cfg.dataDir;
      createHome = false;
      description = "Authelia authentication service";
    };

    # SOPS secrets
    sops.secrets = lib.mkMerge [
      {
        "authelia/jwt_secret".sopsFile = cfg.sops.file;
        "authelia/session_secret".sopsFile = cfg.sops.file;
        "authelia/storage_encryption_key".sopsFile = cfg.sops.file;
      }

      (lib.mkIf cfg.oidc.enable {
        "authelia/oidc/hmac_secret".sopsFile = cfg.sops.file;

        "authelia/oidc/jwks_private_key" = {
          sopsFile = ../../secrets/authelia-oidc-key.pem.enc;
          format = "binary";
          owner = "authelia";
          group = "authelia";
          mode = "0400";
        };
      })

      (lib.mkIf cfg.oidc.enable (
        lib.listToAttrs (map (client: {
          name = client.secretKey;
          value = {
            sopsFile = cfg.sops.file;
          };
        }) oidcClients)
      ))

      (lib.mapAttrs' (name: user: {
        name = userPasswordKey name user;
        value.sopsFile = cfg.sops.file;
      }) cfg.users)
    ];

    # Generated user database
    sops.templates.authelia-users = {
      owner = "authelia";
      group = "authelia";
      mode = "0400";

      content = ''
        users:
        ${lib.concatMapStringsSep "\n"
          (line: "  ${line}")
          (lib.splitString "\n" usersYaml)}
      '';
    };

    # Generated Authelia configuration
    sops.templates.authelia-config = {
      owner = "authelia";
      group = "authelia";
      mode = "0400";

      content = ''
        server:
          address: tcp://127.0.0.1:${toString cfg.hostPort}

        log:
          level: info

        session:
          secret: "${secret "authelia/session_secret"}"
          cookies:
            - name: ${cfg.cookie.name}
              domain: ${cfg.cookie.domain}
              authelia_url: ${cfg.cookie.portalURL}
              same_site: ${cfg.cookie.sameSite}
              expiration: ${cfg.cookie.expiration}
              inactivity: ${cfg.cookie.inactivity}

        storage:
          local:
            path: ${cfg.dataDir}/db.sqlite3
          encryption_key: "${secret "authelia/storage_encryption_key"}"

        notifier:
          filesystem:
            filename: ${cfg.dataDir}/notification.txt

        identity_validation:
          reset_password:
            jwt_secret: "${secret "authelia/jwt_secret"}"

        authentication_backend:
          file:
            path: /config/users_database.yml

        access_control:
          default_policy: one_factor
      '' + lib.optionalString cfg.oidc.enable (''
        identity_providers:
          oidc:
            hmac_secret: "${secret "authelia/oidc/hmac_secret"}"
            jwks:
              - key_id: open-webui-signing
                algorithm: RS256
                use: sig
                key: {{ secret "/config/oidc-private-key.pem" | mindent 10 "|" | msquote }}
            claims_policies:
              sextant:
                id_token:
                  - groups
                  - preferred_username
                  - name
                  - email
            clients:
      '' + clientYaml + "\n");
    };

    # Host-side references
    environment.etc."authelia/config.yml".source =
      config.sops.templates.authelia-config.path;

    environment.etc."authelia/users_database.yml".source =
      config.sops.templates.authelia-users.path;

    # Persistent SQLite and notifier storage
    systemd.tmpfiles.rules = [
      "d ${cfg.dataDir} 0750 authelia authelia - -"
    ];

    # Hardened Authelia Podman service
    systemd.services.podman-authelia = {
      description = "Authelia (Podman)";

      wantedBy = [
        "multi-user.target"
      ];

      after = [
        "network-online.target"
      ];

      wants = [
        "network-online.target"
      ];

      serviceConfig = {
        Restart = "always";
        RestartSec = 5;
        TimeoutStopSec = 60;

        RuntimeDirectory = "authelia";
        RuntimeDirectoryMode = "0700";

        ExecStartPre = [
          "-${pkgs.podman}/bin/podman rm -f authelia"

          "${pkgs.coreutils}/bin/mkdir -p ${cfg.dataDir}"

          "${pkgs.coreutils}/bin/install -o ${toString autheliaUid} -g ${toString autheliaGid} -m 0600 /dev/null /run/authelia/healthcheck.env"
        ];

        ExecStart = lib.concatStringsSep " " (
          [
            "${pkgs.podman}/bin/podman run --rm --name authelia"
            "--pull=missing"

            # Existing networking - unchanged
            "--network=host"

            # Container hardening
            "--security-opt=no-new-privileges"
            "--cap-drop=ALL"
            "--read-only"
            "--tmpfs=/tmp:rw,nosuid,nodev,size=16m"

            # Dedicated non-root identity
            "--user=${toString autheliaUid}:${toString autheliaGid}"

            # Official Authelia healthcheck
            "--health-cmd=/app/healthcheck.sh"
            "--health-interval=30s"
            "--health-timeout=10s"
            "--health-start-period=30s"
            "--health-retries=3"

            # Writable healthcheck environment file
            "-v /run/authelia/healthcheck.env:/app/.healthcheck.env:rw"

            # Read-only SOPS templates
            "-v ${config.sops.templates.authelia-config.path}:/config/config.yml:ro"
            "-v ${config.sops.templates.authelia-users.path}:/config/users_database.yml:ro"

            # Persistent SQLite and notifier storage
            "-v ${cfg.dataDir}:/var/lib/authelia:rw"
          ]

          ++ lib.optionals cfg.oidc.enable [
            "-e X_AUTHELIA_CONFIG_FILTERS=template"
            "-v ${config.sops.secrets."authelia/oidc/jwks_private_key".path}:/config/oidc-private-key.pem:ro"
          ]

          ++ [
            cfg.image
            "authelia"
            "--config /config/config.yml"
          ]
        );

        ExecStop =
          "${pkgs.podman}/bin/podman rm -f authelia";
      };
    };
  };
}

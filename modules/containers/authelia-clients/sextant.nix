{ secret }:
{
  secretKey = "authelia/oidc/sextant_client_secret_hash";

  yaml = ''
    - client_id: sextant
      client_name: Sextant
      client_secret: "${secret "authelia/oidc/sextant_client_secret_hash"}"
      public: false
      authorization_policy: two_factor
      claims_policy: sextant
      require_pkce: true
      pkce_challenge_method: S256
      redirect_uris:
        - https://sextant.fiordland-gar.ts.net/callback
      scopes:
        - openid
        - profile
        - email
        - groups
      response_types:
        - code
      grant_types:
        - authorization_code
      token_endpoint_auth_method: client_secret_basic
  '';
}

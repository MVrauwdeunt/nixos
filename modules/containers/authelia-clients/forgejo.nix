{ secret }:
{
  secretKey = "authelia/oidc/forgejo_client_secret_hash";

  yaml = ''
    - client_id: forgejo
      client_name: Forgejo
      client_secret: "${secret "authelia/oidc/forgejo_client_secret_hash"}"
      public: false
      authorization_policy: two_factor
      require_pkce: true
      pkce_challenge_method: S256
      redirect_uris:
        - https://forgejo.fiordland-gar.ts.net/user/oauth2/authelia/callback
      scopes:
        - openid
        - email
        - profile
        - groups
      response_types:
        - code
      grant_types:
        - authorization_code
      access_token_signed_response_alg: none
      userinfo_signed_response_alg: none
      token_endpoint_auth_method: client_secret_basic
  '';
}

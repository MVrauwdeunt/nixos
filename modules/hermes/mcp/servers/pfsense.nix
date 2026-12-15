# Read-only pfSense MCP for WRAITH.
{ pkgs, inputs, ... }:

let
  package =
    inputs.pfsense-mcp.packages.${pkgs.stdenv.hostPlatform.system}.default;

  launcher = pkgs.writeShellScript "pfsense-wraith-mcp" ''
    set -eu

    env_file="/data/.hermes/profiles/wraith/.env"

    PFSENSE_API_KEY="$(
      ${pkgs.gnused}/bin/sed -n \
        's/^PFSENSE_API_KEY=//p' "$env_file"
    )"

    if [ -z "$PFSENSE_API_KEY" ]; then
      echo "pfSense MCP: API key missing" >&2
      exit 1
    fi

    export PFSENSE_API_KEY
    export PFSENSE_HOST="https://pfSense-6367a9c3ac3cd"
    export PFSENSE_READ_ONLY=true
    export PFSENSE_VERIFY_SSL=true
    export PFSENSE_MODULES="firewall,interface,routing,status,diagnostics"
    export SSL_CERT_FILE="${../certificates/heimdallr.crt}"

    exec ${package}/bin/pfsense-mcp "$@"
  '';

in
{
  services.hermes-agent.mcpServers.pfsense = {
    enabled = true;
    command = "${launcher}";
    args = [];
    timeout = 120;
    connect_timeout = 30;

    tools = {
      exclude = [ "pfsense_report_issue" ];
      resources = false;
      prompts = false;
    };
  };
}

# Specialist MCP servers are opt-in per profile, never global.
{ lib, ... }:

{
  services.hermes-agent.settings.mcp_servers = lib.genAttrs [
    "actual-budget"
    "actual_budget"
    "allos"
    "forgejo"
    "homeassistant"
    "homelable"
    "overlook"
    "pfsense"
    "unifi"
  ] (_: { enabled = false; });
}

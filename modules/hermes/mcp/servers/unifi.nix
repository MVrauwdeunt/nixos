{ ... }:

{
  services.hermes-agent.mcpServers.unifi = {
    enabled = true;

    url = "http://sif.fiordland-gar.ts.net:13000/mcp";

    headers.Authorization = "Bearer \${UNIFI_MCP_TOKEN}";

    timeout = 120;
    connect_timeout = 30;
  };
}

{ ... }:

{
  services.hermes-agent.mcpServers.overlook = {
    enabled = true;
    url = "https://overlook.fiordland-gar.ts.net/mcp";
    timeout = 60;
    connect_timeout = 15;

    tools = {
      include = [
        "problems"
        "area"
        "today"
        "this_week"
        "chores"
        "apps_and_tools"
      ];

      resources = false;
      prompts = false;
    };
  };
}

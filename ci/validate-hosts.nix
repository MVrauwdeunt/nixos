{ flakeRef, scopeJSON }:

let
  flake = builtins.getFlake flakeRef;
  names = builtins.fromJSON scopeJSON;

  select = attrs: selectedNames:
    builtins.listToAttrs (
      map (name: {
        inherit name;
        value = builtins.getAttr name attrs;
      }) selectedNames
    );

  configurations =
    select flake.nixosConfigurations names;

  deployNames = builtins.filter
    (name: builtins.hasAttr name flake.deploy.nodes)
    names;

  deployment = flake.deploy // {
    nodes = select flake.deploy.nodes deployNames;
  };

  checks =
    if deployNames == [] then {}
    else
      flake.inputs.deploy-rs.lib.x86_64-linux.deployChecks
        deployment;

in
assert builtins.isList names;
assert names != [];
assert builtins.all
  (name: builtins.isString name &&
    builtins.hasAttr name flake.nixosConfigurations)
  names;
assert builtins.length names ==
  builtins.length (builtins.attrNames configurations);
{
  names = builtins.attrNames flake.nixosConfigurations;
  deployNodes = builtins.attrNames flake.deploy.nodes;

  systems = builtins.mapAttrs
    (_: host: host.config.system.build.toplevel.drvPath)
    configurations;

  deployChecks = builtins.mapAttrs
    (_: check: check.drvPath)
    checks;
}

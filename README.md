# Gladsheimr

Declarative infrastructure managed with NixOS, Git and reproducible
system configurations.

Gladsheimr combines a local Proxmox environment with external Hetzner
servers. Its services are organised by responsibility, with shared
NixOS modules, container definitions and automated validation.

## Infrastructure

| Host | Role |
|---|---|
| Bifrost | Public gateway and authentication |
| Ratatosk | Mail, Nextcloud and web services |
| Sif | Infrastructure management and development services |
| Saga | Personal applications, documents and data |
| Mimir | Media and entertainment |
| Vili | AI services and assistants |
| Brokkr | Continuous integration and dependency automation |

The flake also provides installer, generic VM and Proxmox VM
configurations.

## Technology

- NixOS flakes and pinned dependencies
- Proxmox and Hetzner
- Podman containers
- Tailscale networking
- SOPS-encrypted secrets
- Forgejo and Forgejo Actions
- Renovate dependency management
- Trivy vulnerability scanning
- CycloneDX software bills of materials
- Dependency-Track
- deploy-rs

## Repository layout

    .forgejo/workflows/  CI and security workflows
    .githooks/           Local Git security checks
    ci/                  CI tooling, image definitions and tests
    deploy/              deploy-rs configuration
    docs/                Architecture and operational documentation
    hosts/               Host-specific configurations
    modules/             Reusable NixOS modules
    pkgs/                Custom packages
    flake.nix            Infrastructure entry point
    flake.lock           Locked flake dependencies
    renovate.json        Dependency update policy

## Documentation

- [Infrastructure architecture](docs/architecture.md)
- [Continuous Integration](docs/ci/README.md)
- [CI security](docs/ci/security.md)
- [CI maintenance and recovery](docs/ci/maintenance.md)
- [CI production acceptance](docs/ci/acceptance.md)

## Development workflow

1. Create a branch from the current main branch.
2. Modify the declarative configuration.
3. Commit and push the changes to Forgejo.
4. Open a pull request.
5. Review the CI results and security findings.
6. Merge the approved changes.
7. Deploy explicitly to the intended host.

## Useful commands

Run these commands from the repository root.

### Inspect the flake

    nix flake show .

### Evaluate a host

    nix eval --raw \
      .#nixosConfigurations.sif.config.system.build.toplevel.drvPath

### Validate the flake

    nix flake check --no-build --no-update-lock-file --show-trace

The complete CI workflow also prepares Hermes evaluation dependencies.

### Deploy a host

    deploy .#sif

Deployment is an explicit administrative operation.
A successful CI run does not automatically deploy a configuration.

### Enable local Git security hooks

    git config core.hooksPath .githooks

Gitleaks must be available locally for these hooks.

## Operational principles

- Git is the source of truth for declarative configuration.
- Dependency changes must be reviewed and validated.
- Secrets must not be committed in plaintext.
- Container images should use immutable digests.
- Automation must preserve recoverability.
- Security findings must be reported without concealing uncertainty.
- Deployment decisions must remain explicit and traceable.

## Project status

Continuous Integration has completed its initial production acceptance.

Continuous Delivery and Continuous Deployment are separate development
phases. Centralised infrastructure alerting through Home Assistant is
planned separately.

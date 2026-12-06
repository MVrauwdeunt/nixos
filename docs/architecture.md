# Gladsheimr Infrastructure Architecture

[Back to repository overview](../README.md)

## Overview

Gladsheimr is a distributed infrastructure built around declarative
NixOS configurations.

Physical infrastructure, virtualisation, application services and
automation have separate responsibilities. Host-specific configuration
is composed from reusable modules.

The architecture described here reflects the repository configuration,
not an independent inventory of every running device or service.

## Logical architecture

```mermaid
flowchart TD
    ADMIN[Administration workstation]
    INTERNET[Internet]
    TS[Tailscale network]
    PROXMOX[Proxmox environment]

    INTERNET --> BIFROST[Bifrost]
    INTERNET --> RATATOSK[Ratatosk]

    ADMIN --> TS
    BIFROST --> TS
    RATATOSK --> TS

    PROXMOX --- SIF[Sif]
    PROXMOX --- SAGA[Saga]
    PROXMOX --- MIMIR[Mimir]
    PROXMOX --- VILI[Vili]
    PROXMOX --- BROKKR[Brokkr]

    TS --- SIF
    TS --- SAGA
    TS --- MIMIR
    TS --- VILI
    TS --- BROKKR

    BROKKR -->|CI and Git operations| SIF
```

The diagram represents logical relationships, not unrestricted network
access. Firewall rules and Tailscale policy determine actual reachability.

## Host responsibilities

| Host | Platform | Primary responsibility |
|---|---|---|
| Bifrost | Hetzner | Public gateway, reverse proxy and authentication |
| Ratatosk | Hetzner | Mailserver, Nextcloud and web services |
| Sif | Proxmox LXC | Infrastructure and development services |
| Saga | Proxmox LXC | Personal applications and data |
| Mimir | Proxmox LXC | Media services |
| Vili | Proxmox LXC | AI services |
| Brokkr | Proxmox VM | Isolated CI and dependency automation |

### Bifrost

Provides the public-facing gateway using Caddy and Authelia.
Reverse proxy definitions are organised as individual virtual hosts.

Source: [hosts/bifrost](../hosts/bifrost/)

### Ratatosk

Provides mail services using Simple NixOS Mailserver, alongside
Nextcloud, Nginx and web-related services.

Source: [hosts/ratatosk](../hosts/ratatosk/)

### Sif

Provides shared infrastructure services, including:

- Forgejo
- Dependency-Track
- Beszel
- UniFi
- NetAlertX
- Homelable
- n8n
- Homebox

The SBOM importer also runs on Sif, transferring validated security
audit inventories from Forgejo to Dependency-Track.

Source: [hosts/sif](../hosts/sif/)

### Saga

Provides personal application services, including:

- Actual Budget and financial integrations
- Wallos
- Immich
- Paperless-ngx
- Mealie
- Karakeep
- Dawarich
- Allos
- AdventureLog

Source: [hosts/saga](../hosts/saga/)

### Mimir

Provides media and entertainment services, including:

- Jellyfin
- Seerr
- Sonarr, Radarr, Lidarr and related applications
- Download and music management services
- MediaMTX

Source: [hosts/mimir](../hosts/mimir/)

### Vili

Provides AI services and integrations, including:

- Open WebUI
- LiteLLM
- Hermes Agent
- Honcho
- Signal CLI

Source: [hosts/vili](../hosts/vili/)

### Brokkr

Provides the CI execution environment and dependency automation.

Brokkr uses a dedicated rootless Podman runner and separate persistent
caches for Nix inputs and Trivy databases.

It is configured as an isolated host and explicitly imports its own
networking, secrets and CI-related modules rather than inheriting all
shared infrastructure services.

CI jobs have no intended production deployment responsibilities.

Source: [hosts/brokkr](../hosts/brokkr/)

## Configuration model

The flake defines the platform, firmware and module composition
for each NixOS configuration.

Shared modules provide common behaviour. Host directories define
host-specific settings and enabled applications.

Container modules expose declarative application options, with
shared functionality provided by common container helpers.

The primary configuration sources are:

- [flake.nix](../flake.nix)
- [flake.lock](../flake.lock)
- [Host configurations](../hosts/)
- [Container modules](../modules/containers/)
- [Deployment definitions](../deploy/default.nix)

## Deployment

deploy-rs currently defines seven infrastructure deployment nodes.

Deployments are initiated explicitly from an administrative system.
The CI runner is not an automatic production deployment agent.

The installer and generic VM configurations are not production
deployment nodes.

## Security boundaries

- Administrative access is separate from application access.
- CI execution is separated from production application workloads.
- Secrets are managed through SOPS.
- Tailscale provides private network connectivity.
- Host firewalls and network policies restrict access.
- Public-facing services are exposed deliberately.

Repository configuration does not constitute a complete description
of external firewall rules, Tailscale ACLs or runtime security state.

## Future development

- Continuous Delivery
- Controlled Continuous Deployment
- Centralised Home Assistant monitoring and alerting
- Explicit deployment health checks and recovery policies

Monitoring and alerting must not depend on AI or LLM services.

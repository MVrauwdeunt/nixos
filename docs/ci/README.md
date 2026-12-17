# Continuous Integration

[Repository overview](../../README.md) |
[Security](security.md) |
[Maintenance](maintenance.md) |
[Acceptance](acceptance.md)

## Purpose

The CI platform validates infrastructure changes before deployment.

Its objectives are:

- Reproducible configuration validation.
- Early detection of configuration errors.
- Infrastructure impact analysis.
- Dependency and container security assessment.
- Efficient execution without sacrificing validation coverage.
- Traceable and maintainable automation.

CI does not deploy infrastructure automatically.

## Architecture

```mermaid
flowchart TD
    DEV[Developer] --> F[Forgejo]
    R[Renovate] --> F

    F --> B[Brokkr CI Runner]

    B --> V[Configuration Validation]
    B --> S[Security Scanning]

    N[Nix Input Cache] --> V
    T[Trivy Database Cache] --> S

    V --> IMP[Infrastructure Impact Report]
    S --> DELTA[Vulnerability Delta]

    IMP --> REVIEW[Pull Request Review]
    DELTA --> REVIEW

    REVIEW --> MAIN[Main Branch]

    MAIN --> AUDIT[Scheduled Security Audit]
    T --> AUDIT

    AUDIT --> ART[Forgejo Security Artifacts]
    ART --> IMPORT[SBOM Importer]
    IMPORT --> DT[Dependency-Track]

    MAIN -. Future .-> CD[Continuous Delivery]
```

## Execution environment

Brokkr is the dedicated CI host.

The runner uses:

- Forgejo Runner.
- Rootless Podman.
- A dedicated unprivileged service account.
- One concurrent CI job.
- A digest-pinned CI container image.
- A three-hour runner timeout.
- Read-only persistent cache mounts.

The CI image is built declaratively using Nix.

Configuration sources:

- [Runner configuration](../../hosts/brokkr/forgejo-runner.nix)
- [Podman configuration](../../hosts/brokkr/podman.nix)
- [CI image definition](../../ci/image.nix)
- [CI image history](../../hosts/brokkr/ci-images.json)

## Workflows

| Workflow | Trigger | Purpose |
|---|---|---|
| brokkr-validation.yaml | Manual | Runner connectivity and isolation |
| nix-check.yml | Pull request, main push, manual | Infrastructure validation |
| security-audit.yml | Daily, manual | Container security audit |

Source: [.forgejo/workflows](../../.forgejo/workflows/)

### Configuration validation

The validation workflow executes the following checks:

1. CI tool availability.
2. Repository and Git history secret scanning.
3. ShellCheck validation.
4. Python regression tests.
5. SOPS encryption metadata and recipient validation.
6. Nix syntax validation.
7. Statix code quality checks.
8. Deadnix unused declaration checks.
9. Infrastructure impact analysis.
10. Hermes evaluation dependency preparation when full validation is required.
11. Full flake and deploy definition validation, unless selective host and
    deploy validation has completed successfully.
12. Container image comparison and vulnerability scanning,
    except on main pushes.

Technical failures must be investigated before merging.

Security findings require separate review. A passing job does not
mean that all findings have been resolved.

### Infrastructure impact analysis

The impact analysis evaluates system derivations for two Git revisions.

Possible results are:

- CHANGED
- UNCHANGED
- ADDED
- REMOVED
- NOT_EVALUATED

The selective planner examines changed container image pins,
host module graphs and effective OCI container definitions.

Selective evaluation is permitted for eligible internal pull
requests targeting main.

If the planner cannot establish a reliable scope, or selected
host evaluation fails, the workflow falls back to full impact
evaluation.

NOT_EVALUATED does not mean UNCHANGED.

For eligible internal pull requests, successful selective validation
replaces the full flake check. Both the selected system derivations and
applicable deploy check derivations must be evaluated successfully.
Missing output or fallback retains full flake validation.
Manual workflow runs and main pushes always perform full validation.

The impact report is not an authoritative deployment manifest.

Implementation:

- [check-impact.sh](../../ci/check-impact.sh)
- [plan-impact.py](../../ci/plan-impact.py)
- [list-host-dependencies.sh](../../ci/list-host-dependencies.sh)
- [validate-hosts.nix](../../ci/validate-hosts.nix)

### Pull request vulnerability analysis

The workflow inventories image references at the base and candidate
Git revisions and determines which images require scanning.

Eligible historical SBOMs can be reused for unchanged immutable
references involved in the comparison.

New image references receive full image scans.

Both scan methods use the same validated and frozen Trivy databases.

When no images require scanning, database preparation and historical
audit retrieval are skipped where applicable.

### Main branch validation

Main branch pushes continue to perform configuration validation.

Container vulnerability scanning is not repeated on main pushes.
Pull request security analysis and scheduled audits provide the
container vulnerability assessment.

### Concurrency

Obsolete validation runs for the same pull request are cancelled
when a newer revision requires validation.

The concurrency group separates pull requests from other event types.

## Persistent caches

### Nix input cache

Host path:

    /var/lib/nix-ci-cache

CI container path:

    /nix-ci-cache

The cache contains archived flake inputs obtained from main.

It is maintained independently of CI jobs and mounted read-only.

The refresh service verifies previously recorded checksums and
skips archive operations when flake.nix and flake.lock are unchanged.

### Trivy database cache

Host path:

    /var/lib/trivy-ci-cache

CI container path:

    /trivy-ci-cache

The cache provides trusted vulnerability and Java database snapshots.

CI jobs copy validated databases into private working directories.
Jobs do not modify the shared snapshot.

Invalid or unavailable snapshots trigger normal database preparation.

## Dependency automation

Renovate runs on Brokkr using a separate service account.

It manages supported Nix dependencies and container image references
defined in reusable container modules.

Current policy includes:

- Digest pinning.
- Dependency Dashboard.
- Two new pull requests per hour.
- Two concurrent Renovate pull requests.
- Rebasing outdated branches.
- Grouping regular container updates by evaluated host ownership.
- Restrictions on database major and selected minor updates.
- Manual updates for selected specialised images.
- Guarded automerge for regular single-host container updates.

Forgejo merge policies are configured separately.

Source: [renovate.json](../../renovate.json)

Host-specific rules are generated from the committed NixOS module graph.
Regenerate them after committing changes to module ownership:

    python3 -B ci/renovate-host-rules.py
    git add renovate.json

Routine minor, patch and digest updates share a host-specific PR.
Shared modules have their own scope; databases, major updates,
initial digest pins and critical infrastructure stay outside routine groups.
Existing dependency restrictions remain in effect.
Unowned modules retain their previous Renovate behavior.
CI verifies the generated rules on relevant internal PRs that require
full validation. Selective container-only PRs reuse the existing impact proof.

## Artifact types

| Artifact | Purpose |
|---|---|
| vulnerability-delta-RUN-ATTEMPT | Pull request security comparison |
| security-audit-RUN-ATTEMPT | Complete validated audit inventory |
| security-delta-RUN-ATTEMPT | Historical audit comparison |

Artifacts and Actions logs are retained for 30 days under the
configured retention policy.

## Validation boundary

CI evaluates NixOS and deploy-rs definitions but does not normally
build complete system closures or execute deployments.

Runtime compatibility, data migrations and service health require
separate deployment validation.

These responsibilities belong to subsequent CD phases.


### Renovate automatic merges

Regular single-host minor, patch and digest updates may merge
automatically after required Forgejo validation succeeds.

New HIGH or CRITICAL vulnerability findings, severity increases,
or incomplete changed-image comparisons block automatic merges.

Databases, critical infrastructure, shared modules, major updates,
initial digest pins and Nix inputs remain subject to manual merging.

The protected main branch must require successful status checks
and current branches without administrator bypass.

Automatic merging does not trigger deployment.

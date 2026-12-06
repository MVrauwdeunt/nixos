# CI Production Acceptance

[CI overview](README.md)

## Acceptance record

Date: 2026-12-06

Reviewed configuration revision:

    095f0d4ab7cad84051544bf80d605460ce4f6a32

This document records the initial production acceptance of the
Gladsheimr CI platform.

It describes observed results at the acceptance date.
It is not a live operational status report.

## Acceptance matrix

| Capability | Acceptance evidence | Result |
|---|---|---|
| Persistent Nix cache | Production CI cache retrieval | Passed |
| Automatic Trivy refresh | Scheduled service executions | Passed |
| Trivy cache in scheduled audit | Audit 482 | Passed |
| Trivy cache in PR validation | Run 506 | Passed |
| Selective host evaluation | Run 506 | Passed |
| Daily selective audit | Audit 338 | Passed |
| Weekly full audit | Audit 482 | Passed |
| SBOM generation and validation | Audit 482 | Passed |
| Historical vulnerability delta | Audits 359 and 482 | Passed |
| Automatic SBOM importer | Scheduled execution on Sif | Passed |
| Latest audit import processing | Artifact 190 | Passed |
| Renovate automation | Production dependency updates | Passed |
| Obsolete PR cancellation | Observed cancelled validation run | Passed |
| Nix store maintenance | Manual production execution | Passed |
| CI image maintenance | Manual production execution | Passed |
| Forgejo retention configuration | Active settings on Sif | Passed |

All sixteen defined functional acceptance points have supporting
production evidence within the agreed scope.

Remaining operational checks and security limitations are recorded
separately below.

## Daily selective audit

Run: 338

Date: 2026-12-03

| Metric | Result |
|---|---:|
| Image references | 74 |
| Successful SBOM rescans | 73 |
| Full image scans | 1 |
| Full image scans avoided | 98.65% |
| Job duration | 9m 45s |

This run demonstrated successful selective scanning and complete
audit publication.

## Weekly full audit

Run: 482

Date: 2026-12-06

Revision:

    f0d4928bf96020d7a67c8c87ef6faab8ddc309ec

| Metric | Result |
|---|---:|
| Image references | 74 |
| Full image scans | 74 |
| Successful vulnerability reports | 74 |
| Validated CycloneDX SBOMs | 74 |
| Failed scans | 0 |
| Job duration | 36m 01s |
| Database snapshot retrieval | Approximately 24 seconds |
| Audit artifact ID | 190 |
| Historical delta artifact ID | 191 |

The audit successfully used the persistent trusted Trivy snapshot.

The completed audit archive contained 152 files.

Archive SHA256:

    c637a50ba95f07d756668bc406732261a7bbb4b554e19e5a6935e1baf70221fd

The downloaded archive passed CRC verification and matched the
SHA256 hash reported by Forgejo.

The historical vulnerability comparison against audit 359 was
reported as complete.

## Pull request validation

Run: 506

Pull request: 136

Date: 2026-12-06

Change: Open WebUI v0.12.3 to v0.13.5.

Base revision:

    6297bb0906403d8f41f22d6063b3c825d78947eb

Candidate revision:

    b1c07429d62283bf6254328411db492ad2ee0ff4

| Metric | Result |
|---|---:|
| Automated regression tests | 236 passed |
| Git history commits scanned | 566 |
| Gitleaks findings | 0 detected |
| Selected impact hosts | 1 of 10 |
| Selected host | Vili |
| Full flake validation | Passed |
| Unchanged image references | 73 |
| Updated image references | 1 |
| Historical SBOM rescans | 1 |
| Full candidate image scans | 1 |
| SBOM scan failures | 0 |
| Trusted Trivy snapshot | Used |
| Job duration | 9m 29s |
| Vulnerability delta artifact ID | 208 |

The remaining nine hosts were marked NOT_EVALUATED in the selective
impact report.

All ten configurations subsequently passed full flake validation.

The two deploy check derivations were evaluated, not built or
executed.

### Open WebUI vulnerability comparison

| Metric | Result |
|---|---:|
| Baseline findings | 1145 |
| Candidate findings | 713 |
| Added findings | 452 |
| Removed findings | 884 |
| Changed findings | 227 |
| Increased severity among matched findings | 0 |
| Ambiguous finding groups | 34 |

Image pairing was complete.
Installation-level vulnerability matching was incomplete.

This limitation was reported explicitly and was not treated as a
successful match.

The reduced total finding count does not establish that every
removed finding represents a confirmed security fix.

The downloaded vulnerability delta archive contained eight files
and passed CRC verification.

Archive SHA256:

    5611d941b8d95adf3b9ef99197d82e0857d55c14fd6e5dae23ea8d5cd1baa3f0

The hash matched the Forgejo upload log.

## SBOM importer acceptance

Artifact 190 from audit 482 was recorded in the completed artifact
table on Sif.

All 74 upload records had status idle.

No new rejected artifacts or rejected SBOMs were recorded.

Two historical rejection records remained:

- Artifact 1: ambiguous SoulSync repository digest.
- Artifact 25: Mealie BOM schema validation failure.

The historical rejections did not prevent processing of newer
artifacts.

An idle upload token does not prove that downstream Dependency-Track
analysis completed successfully.

## Maintenance acceptance

### Nix store

A manual production maintenance execution on Brokkr completed
successfully.

Observed results:

- 43 store paths removed.
- Approximately 1.2 GiB reclaimed by garbage collection.
- Approximately 91.1 MiB saved through store optimisation.
- All existing system generations retained under the age policy.

No old generation was eligible for deletion during this execution.

### CI images

A manual execution while CI containers were active correctly skipped
cleanup.

A later idle execution removed two eligible historical CI images.

The current CI image, two previous CI releases and unrelated images
were preserved.

### Persistent caches

Nix cache verification and unchanged-input skipping were
demonstrated successfully in production.

The Trivy refresh service published valid snapshots during six
observed scheduled executions on the acceptance date.

The vulnerability database was refreshed before expiry.

### Forgejo retention

The following settings were confirmed on Sif:

    ARTIFACT_RETENTION_DAYS = 30
    LOG_RETENTION_DAYS = 30

The Forgejo container service was active after deployment.

## Performance observations

| Operation | Observed duration |
|---|---:|
| Cold Trivy database preparation | Approximately 136 seconds |
| Trusted snapshot preparation | Approximately 24 seconds |
| Daily selective audit 338 | 9m 45s |
| Weekly full audit 482 | 36m 01s |
| Open WebUI PR validation 506 | 9m 29s |

These measurements come from different production runs and test
conditions. They are not controlled benchmarks or performance
guarantees.

They demonstrate the practical benefit of avoiding repeated
database downloads and unnecessary full image scans.

## Known limitations

- Full flake validation evaluates configurations without building
  all complete system closures.
- Selective impact analysis is not sufficient as an automatic
  deployment selection mechanism.
- Complete SBOM and image scan equivalence has not been demonstrated.
- Vulnerability finding matches can remain ambiguous.
- A successful scan does not establish runtime exploitability.
- No universal vulnerability severity-based merge gate is enabled.
- Dependency-Track upload state is not proof of completed analysis.
- External Forgejo branch protection and network ACL settings are
  not fully represented by repository configuration.
- Some existing non-blocking evaluation and test warnings remain.
- Maintenance and deployment do not yet share a common exclusion lock.

## Outstanding operational checks

The following checks do not block initial CI acceptance:

- First scheduled weekly Nix maintenance execution.
- First scheduled weekly CI image maintenance execution.
- Deletion of genuinely expired system generations.
- Actual deletion of expired Forgejo artifacts and job logs.
- Production Nix cache refresh after a future flake input change.
- Complete manual Nix cache recovery exercise.
- Continued review of resource usage and security findings.

Centralised monitoring and alerting is intentionally deferred to
a separate Home Assistant project.

## Acceptance decision

The CI platform is functionally accepted within its defined scope.

No automatic production deployment capability is accepted by
this document.

The next development phase is Continuous Delivery, followed by
controlled Continuous Deployment.

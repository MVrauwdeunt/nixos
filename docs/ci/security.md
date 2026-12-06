# CI Security Architecture

[CI overview](README.md)

## Security objectives

- Prevent accidental disclosure of secrets.
- Limit CI privileges and infrastructure access.
- Preserve image identity and reproducibility.
- Detect known container vulnerabilities.
- Maintain reliable software inventories.
- Report incomplete comparisons explicitly.

## Runner isolation

Brokkr uses a dedicated rootless Podman environment.

CI containers are configured without privileged mode.
The Podman management socket is not intentionally exposed to jobs.

Only explicitly permitted persistent cache directories are mounted,
and these are mounted read-only.

The runner itself receives its credential through systemd
LoadCredential and SOPS-managed secrets.

Brokkr has dedicated firewall and Tailscale configuration.

The manual Brokkr validation workflow checks selected network paths,
runtime sockets and host secret paths.

Passing these checks demonstrates the tested isolation boundaries,
not absolute isolation against every possible attack.

External firewall rules and Tailscale access policies must be
maintained separately.

## Secret protection

### Gitleaks

Gitleaks scans:

- The repository working tree.
- The available Git history.

Local pre-commit and pre-push hooks provide additional protection.

Enable the hooks using:

    git config core.hooksPath .githooks

Local hooks are not a replacement for server-side validation.

### SOPS

Secrets are stored in encrypted files using SOPS.

CI verifies encryption metadata and expected recipients.

The CI runner does not need production decryption keys.

SOPS validation does not establish that every secret is valid,
current or available on its intended deployment target.

## Container identity

Container images should be pinned using immutable SHA256 digests.

Example:

    registry.example/application:version@sha256:DIGEST

The digest identifies the referenced image manifest.
A tag alone does not provide equivalent immutability.

The inventory is generated from supported registry references in
tracked Nix files. It is not a discovery scan of running containers.

## Vulnerability scanning

Trivy scans container images and eligible CycloneDX SBOMs.

Current scan policy:

- Platform: linux/amd64.
- Scanner: vulnerabilities.
- Reported severities: HIGH and CRITICAL.
- Package inventory retained.
- Database updates disabled during individual comparisons.

A scan with zero findings is not proof that an image is secure.

Scanner coverage depends on supported operating systems, package
metadata, vulnerability intelligence and application composition.

## Trusted Trivy databases

The host refresh service maintains a trusted read-only snapshot.

Database validation includes:

- Expected Trivy version.
- Database schema versions.
- Required files and metadata.
- Database age and expiry.
- SHA256 checksums.

The vulnerability database has a maximum accepted age of 24 hours.
The Java database has a maximum accepted age of 72 hours.

The refresh service attempts to renew databases before expiry.

CI copies the snapshot into a private workspace and verifies its
integrity before use.

If the shared snapshot cannot be trusted, normal database preparation
is used instead. Invalid local databases must not be used.

Database file hashes are checked during combined scans to detect
unexpected changes.

## Pull request security comparisons

The comparison pipeline identifies added, removed and updated image
references.

For eligible image updates:

1. Retrieve the latest suitable trusted main audit.
2. Validate the historical artifact and image identity.
3. Rescan the previous image inventory using its SBOM.
4. Scan the candidate image.
5. Compare the resulting vulnerability findings.

If historical SBOM reuse fails, a full image scan is required.

The same frozen database files are used for both scan methods.

This reduces differences caused by vulnerability database changes,
but does not guarantee identical detection coverage between methods.

## Finding interpretation

| Status | Meaning |
|---|---|
| Added | A finding appears in the candidate report |
| Removed | A baseline finding is no longer matched |
| Changed | A matched finding has changed attributes |
| Unchanged | A matched finding has not changed |
| Ambiguous | Reliable installation-level matching is unavailable |

An added finding is not automatically a confirmed regression.

A removed finding is not automatically a confirmed fix.

An ambiguous finding must not be silently treated as resolved.

The comparison deliberately preserves uncertainty.

## Security audit schedule

The security audit runs daily at 03:00 UTC on main.

Normal daily operation uses historical SBOMs for eligible immutable
image references.

Full image scans are performed when:

- An image changes.
- A suitable historical SBOM is unavailable.
- Historical SBOM validation or scanning fails.
- A manual full audit is requested.
- The weekly Sunday audit is executed.

A completed audit must contain the expected image inventory,
vulnerability reports and validated CycloneDX SBOMs.

Historical comparisons are published separately.
An incomplete historical comparison does not invalidate an otherwise
successful audit inventory.

## SBOM validation

CycloneDX SBOMs are generated from image scan package inventories.

The normalisation process removes exact duplicate objects and
repeated dependency references where appropriate.

Distinct component objects must not be silently merged.

CycloneDX CLI validates the resulting documents.

Schema validity does not establish that an SBOM contains every
component present in the image.

## Historical audit trust

Historical artifacts must originate from suitable successful
scheduled or manually dispatched main branch audit runs.

Validation includes:

- Run and artifact identity.
- Branch and platform.
- Revision metadata.
- Archive safety and size restrictions.
- Expected report and SBOM inventory.
- Image identity.
- Successful scan and SBOM exit codes.

Historical artifacts are not blindly trusted.

## Dependency-Track

The SBOM importer runs on Sif.

It retrieves validated audit artifacts and uploads their SBOMs
to Dependency-Track using repository and digest-based identities.

Importer state is retained in:

    /var/lib/sbom-importer/state.sqlite3

Historical invalid artifacts and invalid individual SBOMs can be
recorded as rejected without blocking valid future imports.

Transient failures remain retryable.

An accepted upload indicates that Dependency-Track accepted the
request. An idle processing token does not independently prove
successful downstream analysis.

Dependency-Track provides additional ongoing component vulnerability
assessment, including findings outside the CI severity selection.

## Security gates

The current CI implementation distinguishes technical validation
failures from security findings.

Technical scan failures can fail validation.

New HIGH or CRITICAL findings are not automatically rejected by
a universal severity-based merge policy.

Review significant findings before approving changes, especially:

- Newly detected CRITICAL vulnerabilities.
- Internet-facing applications.
- Database updates.
- Unsupported operating systems.
- Incomplete or ambiguous comparisons.

Automatic deployment security policy remains a separate CD decision.

## Known limitations

- Native Nix packages are not comprehensively covered by container
  vulnerability scans.
- SBOM and full image scan equivalence has not been established for
  every image.
- Image scanning does not establish runtime exploitability.
- Evaluating a deployment definition does not test its activation.
- Mutable references reduce reproducibility.
- Repository validation cannot verify every external access policy.

CI provides evidence for informed decisions, not a guarantee of
absolute security.

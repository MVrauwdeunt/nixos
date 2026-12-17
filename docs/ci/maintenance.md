# CI Maintenance and Recovery

[CI overview](README.md)

## Maintenance principles

- Preserve rollback options.
- Avoid unrestricted image and volume pruning.
- Keep shared caches read-only for CI jobs.
- Validate data before publishing it.
- Do not silently discard failed security results.
- Investigate failures before performing destructive recovery.

## Maintenance schedule

Times are local to the relevant host unless explicitly stated.

| Task | Schedule |
|---|---|
| Nix input cache refresh | Every two hours, even hours at :15 |
| Trivy database refresh | Every two hours, odd hours at :05 |
| Renovate | Every four hours |
| Container security audit | Daily at 03:00 UTC |
| Full container audit | Sunday |
| SBOM import | 15 minutes after the previous run becomes inactive |
| Nix store maintenance | Monday at 06:35 |
| CI image maintenance | Monday at 07:15 |

Brokkr timers include configured randomised delays.

The weekly maintenance timers are not persistent. Missed runs
are not automatically executed immediately after boot.

## Routine checks

On Brokkr:

    systemctl --failed

    systemctl list-timers --all | grep -E \
      'nix-ci-cache|trivy-ci-cache|renovate|maintenance'

    df -h /
    free -h

Check runner health:

    sudo systemctl status forgejo-runner.service

    sudo journalctl -u forgejo-runner.service \
      -n 100 --no-pager

Inspect the dedicated rootless container store:

    cd /tmp

    sudo -u forgejo-runner -H \
      env XDG_RUNTIME_DIR=/run/user/1001 \
      podman ps -a

    sudo -u forgejo-runner -H \
      env XDG_RUNTIME_DIR=/run/user/1001 \
      podman system df -v

Do not use the root-owned Podman store when investigating the
rootless runner.

## Nix input cache

Source:
[hosts/brokkr/nix-ci-cache.nix](../../hosts/brokkr/nix-ci-cache.nix)

Cache directory:

    /var/lib/nix-ci-cache

Integrity manifest:

    /var/lib/nix-ci-cache-state/manifest

Inspect the service:

    sudo journalctl -u nix-ci-cache.service \
      --since today --no-pager

Trigger a manual refresh:

    sudo systemctl start nix-ci-cache.service

The refresh service retrieves flake.nix and flake.lock from main.

If their combined fingerprint has not changed and recorded checksums
remain valid, the archive operation is skipped.

Storage safeguards:

- Stop archive operations at 15 GiB cache usage.
- Require at least 20 GiB free space before archiving.
- Recheck thresholds after archive operations.

These are safeguards, not hard storage quotas. The unchanged-input
fast path verifies integrity without repeating archive operations.

### Nix cache integrity verification

Inspect cache size:

    sudo du -sh /var/lib/nix-ci-cache

Verify the recorded cache files:

    sudo sh -c '
      tail -n +2 /var/lib/nix-ci-cache-state/manifest |
        (cd /var/lib/nix-ci-cache && sha256sum --check --strict --quiet)
    '

A non-zero exit status requires investigation.

### Nix cache recovery

Do not regenerate the manifest merely to hide checksum failures.

A complete cache rebuild is the preferred recovery approach when
the integrity of the existing cache cannot be established.

Recovery outline:

1. Ensure that no CI jobs or cache refreshes are running.
2. Stop the runner and Nix cache timer.
3. Preserve the existing cache and manifest as recovery evidence.
4. Create an empty root-owned cache directory with mode 0755.
5. Move the old manifest out of the active state directory.
6. Run nix-ci-cache.service to recreate and verify the cache.
7. Confirm that the new manifest and archived inputs are valid.
8. Restart the timer and runner.
9. Confirm a successful CI run before deleting the old cache.

Check available disk space before retaining a second cache.

This complete rebuild procedure has not yet been exercised in
production. Do not remove the preserved cache prematurely.

## Trivy database cache

Sources:

- [trivy-ci-cache.nix](../../hosts/brokkr/trivy-ci-cache.nix)
- [refresh-trivy-cache.sh](../../hosts/brokkr/refresh-trivy-cache.sh)
- [trivy_databases.py](../../ci/trivy_databases.py)

Inspect the refresh service:

    sudo journalctl -u trivy-ci-cache-refresh.service \
      --since today --no-pager

Trigger a manual refresh:

    sudo systemctl start trivy-ci-cache-refresh.service

Inspect the active snapshot:

    sudo readlink /var/lib/trivy-ci-cache/current

    sudo du -sh /var/lib/trivy-ci-cache/current/

Verify its contents:

    sudo sh -c '
      cd /var/lib/trivy-ci-cache/current &&
      sha256sum --check SHA256SUMS
    '

Read database metadata:

    sudo cat /var/lib/trivy-ci-cache/current/db/metadata.json

    sudo cat /var/lib/trivy-ci-cache/current/java-db/metadata.json

The refresh service requires at least 12 GiB free space.

It prepares a private staging snapshot, validates it and publishes
it atomically under a lock.

A failed refresh must not replace the previous valid snapshot.

The refresh service and CI image must use compatible Trivy versions.

Never edit database files in the published snapshot manually.

## Renovate

Source:

- [renovate.nix](../../hosts/brokkr/renovate.nix)
- [renovate.json](../../renovate.json)

Inspect the latest execution:

    sudo journalctl -u renovate.service -n 100 --no-pager

Trigger a manual dependency scan:

    sudo systemctl start renovate.service

Review the Dependency Dashboard in Forgejo.

Investigate repeated registry failures, authentication failures
and outdated pull requests before changing update limits.

Renovate has separate Forgejo and GitHub credentials.
Credential expiry and rotation remain administrative tasks.

## Nix store maintenance

Sources:

- [maintenance.nix](../../hosts/brokkr/maintenance.nix)
- [nix-maintenance.py](../../hosts/brokkr/nix-maintenance.py)

Preview eligible system generations:

    sudo brokkr-nix-maintenance

Apply scheduled maintenance manually:

    sudo systemctl start brokkr-nix-maintenance.service

Review the result:

    sudo journalctl -u brokkr-nix-maintenance.service \
      -n 100 --no-pager

The maintenance policy preserves:

- Generations from the previous 14 days.
- At least five preceding generations, where available.
- The current system generation.
- Generations newer than the active generation.
- Generations associated with running and booted systems.

The implementation understands deploy-rs activation wrappers.

After generation retention, it executes normal Nix garbage collection
and store optimisation.

Do not substitute unrestricted nix-collect-garbage -d for this policy.

Avoid running maintenance concurrently with a deployment.
A shared deployment and maintenance lock is not yet implemented.

## CI image maintenance

Source:

- [image-maintenance.py](../../hosts/brokkr/image-maintenance.py)
- [ci-images.json](../../hosts/brokkr/ci-images.json)

The first entry in ci-images.json defines the active CI image.

The next two entries are preserved for rollback.

Older explicitly recorded images may be removed when they satisfy
the maintenance identity and usage checks.

Unknown images and images referenced by existing containers are
preserved.

Preview:

    cd /tmp

    sudo -u forgejo-runner -H \
      env XDG_RUNTIME_DIR=/run/user/1001 \
      brokkr-image-maintenance

Execute maintenance:

    sudo systemctl start brokkr-image-maintenance.service

Inspect results:

    sudo journalctl -u brokkr-image-maintenance.service \
      -n 100 --no-pager

Maintenance skips cleanup when active containers are detected.

This reduces interference with CI jobs but does not provide a
transactional lock against new job scheduling.

Never use unrestricted podman system prune --all --volumes as a
replacement for this policy.

## Updating the CI image

Source: [ci/image.nix](../../ci/image.nix)

Perform CI image changes as a dedicated maintenance change.

Proposed procedure:

1. Update the image definition and increment its version.
2. Review tool compatibility.
3. Build the image from the repository root.
4. Load and publish it to the Forgejo container registry.
5. Record and verify the registry digest.
6. Prepend the new immutable reference to ci-images.json.
7. Preserve the existing image history without duplicates.
8. Review and merge the configuration change.
9. Deploy Brokkr explicitly.
10. Run runner validation and configuration validation.

Build and load commands:

    nix build --impure --file ci/default.nix

    podman load --input result

Use the resulting image name and version when tagging and pushing
the image to the registry.

Do not replace an existing release tag with a different image.

The cache refresh version requirement is derived from pkgs.trivy.
Rebuild the CI image from the same Nix flake when Trivy changes.
Verify that both scanner versions match before deployment.

The complete release procedure must be validated for each new CI
image version.

## Security audit recovery

If a scheduled audit fails:

1. Inspect the failed workflow log.
2. Determine whether the failure concerns database preparation,
   historical artifact retrieval, image access, scanning or SBOM
   validation.
3. Correct the underlying issue.
4. Dispatch the security-audit workflow on main.
5. Enable force_full when a fresh complete inventory is required.
6. Verify successful artifact publication.

Do not import partial or unsuccessful audit inventories.

## SBOM importer

The importer runs on Sif.

Inspect status:

    sudo systemctl status sbom-importer.timer

    sudo journalctl -u sbom-importer.service \
      --since today --no-pager

Trigger a manual import:

    sudo systemctl start sbom-importer.service

### Inspect importer state

If SQLite is not installed, use a temporary Nix shell:

    nix shell nixpkgs#sqlite

Run the following read-only query:

    sudo "$(command -v sqlite3)" -readonly \
      /var/lib/sbom-importer/state.sqlite3 <<'SQL'
    .headers on
    .mode column

    SELECT id FROM artifacts
    ORDER BY id DESC LIMIT 10;

    SELECT artifact_id, status, COUNT(*) AS count
    FROM uploads
    GROUP BY artifact_id, status
    ORDER BY artifact_id DESC;

    SELECT id, reason FROM rejected_artifacts;

    SELECT artifact_id, reason FROM rejected_boms;
    SQL

Do not query or publish the complete uploads table unnecessarily.
It also contains processing tokens and project identifiers.

Do not delete importer state to force a retry without investigating
the consequences.

Previously rejected artifacts remain recorded for traceability.

## Forgejo retention

Source:
[modules/containers/forgejo.nix](../../modules/containers/forgejo.nix)

Configured retention:

- Actions artifacts: 30 days.
- Actions job logs: 30 days.

Verify on Sif:

    sudo systemctl is-active podman-forgejo.service

    sudo grep -iE \
      '^(ARTIFACT_RETENTION_DAYS|LOG_RETENTION_DAYS)[[:space:]]*=' \
      /var/lib/forgejo/gitea/conf/app.ini

Review Forgejo's built-in scheduled cleanup tasks in the
administration interface.

Do not manually remove Actions storage directories.

Retention of existing artifacts may depend on their original
expiry metadata.

Container registry packages are not covered by this Actions
retention policy.

## Runner recovery

Before restarting the runner, inspect active jobs and identify
the underlying failure.

    sudo systemctl status forgejo-runner.service

    sudo journalctl -u forgejo-runner.service \
      -n 100 --no-pager

If a restart is necessary, ensure that interrupting active jobs
is acceptable:

    sudo systemctl restart forgejo-runner.service

Verify runner connectivity and dispatch the manual Brokkr validation
workflow before resuming normal operation.

## Configuration rollback

Prefer redeploying a known-good, reviewed Git revision from an
administrative workstation.

Inspect the previous system configuration and expected consequences
before activating it.

Brokkr generation maintenance preserves rollback candidates.

Configuration rollback does not automatically reverse database
migrations or restore application data.

Deployment recovery procedures must account for persistent state
and application-specific compatibility.

## Monitoring

Centralised monitoring and alerting will be implemented separately
through Home Assistant.

No operational alerting dependency on an LLM is required or intended.

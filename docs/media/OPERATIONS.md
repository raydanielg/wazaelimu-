# Media Operations

## Bootstrap and verification

```bash
python manage.py bootstrap_media_profiles
python manage.py verify_media
```

Bootstrap is idempotent. It registers 22 Module 10 permissions, assigns appropriate administrator/creator permissions and creates controlled profiles for image thumbnails, PDF metadata and the disabled video profile.

`verify_media` reports missing permissions, missing primary objects, quarantine state mismatches and expired open sessions. It exits nonzero for serious integrity failures.

## Storage reconciliation

```bash
python manage.py reconcile_media_storage --dry-run
```

The command checks active database object records against provider existence and reports missing objects/provider errors. Report-only mode is the safe default operational posture. Automatic deletion or repair of production objects is not implemented and must require explicit policy.

## Expired upload cleanup

```bash
python manage.py cleanup_expired_uploads --dry-run
python manage.py cleanup_expired_uploads
```

Cleanup expires abandoned sessions and aborts provider multipart uploads using the stored upload reference. It does not remove completed assets.

## Processing recovery

```bash
python manage.py retry_failed_media_jobs --dry-run
python manage.py retry_failed_media_jobs --job-id <uuid>
python manage.py rebuild_media_metadata --dry-run
```

Processing jobs have bounded attempts and deterministic idempotency keys. A periodic task marks stale running jobs failed with `worker_timeout`. Manual retries are visible operator actions and should be correlated with incident investigations.

## Quarantine inspection

```bash
python manage.py inspect_quarantine
```

The command prints safe metadata only. It must not print file contents, malware payloads, signed URLs or object keys. Release requires a clean rescan and explicit permission.

## Celery tasks

- `scan_media_asset_task` scans and chains clean assets into processing.
- `process_media_asset_task` processes/reprocesses an asset through the idempotent processing boundary.
- `cleanup_expired_uploads_task` expires abandoned uploads.
- `reconcile_media_processing_jobs_task` marks stale running jobs failed.

The configured beat schedule runs cleanup every 15 minutes and job reconciliation every 10 minutes.

## Observability gap

Domain events and access audits are persisted locally, but metrics dashboards, alert thresholds, provider latency monitoring, queue-depth alerts and production runbooks are not yet implemented/certified.

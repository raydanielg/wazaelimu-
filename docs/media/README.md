# Module 10 — Media Management and Secure File Storage

Module 10 is Waza Elimu's canonical media infrastructure boundary. It owns upload sessions, media assets, storage objects, scan results, quarantine records, processing jobs, renditions, provider events, media access audits and controlled media delivery.

PostgreSQL is authoritative for metadata and lifecycle state. Object storage holds file bytes. Redis/Celery coordinate asynchronous work but are not permanent media records.

## Ownership boundaries

Module 10 does **not** own users, RBAC, creator/publisher verification, institutions, educational taxonomy, resources, resource versions, moderation decisions, entitlements, readers, players or notifications. In particular:

- Module 02 provides authenticated users.
- Module 03 provides permissions and security-context checks.
- Module 05 validates creator/publisher ownership and eligibility.
- Module 09 owns `Resource`, `ResourceVersion` and `ResourceMediaReference`.
- Module 09's media adapter reads only safe Module 10 asset state and fails closed when an asset is missing, unsafe or not ready.

## Implemented locally

- Server-mediated resumable/chunked uploads.
- Upload idempotency, cancellation, expiry and active-upload quotas.
- Per-chunk and final SHA-256 verification.
- Server-generated private object keys.
- Local private storage adapter and an uncertified S3-compatible adapter.
- Extension, size, MIME/signature and declared-MIME validation.
- EPUB container sanity validation; PDF parsing validation; image decoding validation.
- Development-only EICAR scanner and fail-closed unavailable scanner behavior.
- Quarantine and permission-controlled release after a clean rescan.
- Image thumbnails, PDF page metadata and controlled processing profiles.
- Idempotent bounded processing-job records.
- Short-lived application-signed delivery tokens.
- Provider webhook signature/timestamp verification, replay deduplication and safe payload storage.
- Cleanup, reconciliation, verification and retry management commands.
- Module 09 readiness integration.

## Not production-certified

Real S3 connectivity, production malware scanning, video transcoding/HLS, CDN delivery, managed provider webhooks, direct browser-to-storage uploads, entitlement-authorized original delivery, performance/load behavior and disaster recovery are **not** certified.

## Configuration

Environment-backed settings include:

- `MEDIA_STORAGE_PROVIDER` (`local` by default)
- `MEDIA_STORAGE_ROOT`
- `MEDIA_UPLOAD_SESSION_HOURS`
- `MEDIA_UPLOAD_CHUNK_SIZE`
- `MEDIA_MAX_ACTIVE_UPLOADS_PER_USER`
- `MEDIA_MAX_UPLOAD_SIZE`
- `MEDIA_SCANNER_PROVIDER` (`unavailable` by default)
- `MEDIA_DELIVERY_TOKEN_SECONDS`
- `MEDIA_IMAGE_MAX_PIXELS`
- `MEDIA_PDF_MAX_PAGES`
- `MEDIA_S3_BUCKET`, endpoint, region and credentials
- `MEDIA_PROVIDER_WEBHOOK_SECRETS`

Secrets must come from the environment or a secrets manager. They must not be placed in source control or editable platform settings.

## Setup and verification

```bash
python manage.py migrate
python manage.py bootstrap_media_profiles
python manage.py verify_media
pytest apps/media_management/tests/test_module10.py -q --no-cov
```

# Media Architecture

## Domain separation

The upload and media lifecycles are intentionally separate:

1. `UploadSession` is the resumable transfer negotiation.
2. `UploadPart` is one verified chunk.
3. `MediaAsset` is the canonical logical asset after completion.
4. `StorageObject` is a physical provider object and private key.
5. `MediaRendition` is a validated derivative object.
6. `MediaProcessingJob` is asynchronous processing state.
7. `MediaScanResult` is scanner evidence.
8. `MediaQuarantineRecord` is the security containment workflow.
9. `MediaAccessAudit` records delivery issuance and denial.
10. `MediaEvent` is the durable local domain-event record.

These records are not collapsed because transfer state, byte location, security state, processing state and delivery authorization change independently.

## Upload flow

1. The authenticated caller initiates an upload.
2. Module 03 checks upload permission.
3. Module 05 validates creator/publisher ownership and eligibility.
4. The server validates purpose, extension, size and active-upload quota.
5. The server creates an unpredictable session and private staging key.
6. Chunks are uploaded through authenticated application endpoints.
7. Chunk checksums, ordering/count and size constraints are verified.
8. Completion assembles/copies the object, validates final size/checksum and scans actual bytes for type/signature evidence.
9. A `MediaAsset` and original `StorageObject` are created in validating state.
10. Celery scanning runs and clean assets chain into processing.
11. Only clean, successfully processed or not-required assets become `ready`.

The current protocol is server-mediated base64 JSON chunks. It is resumable but not direct browser-to-S3 multipart transfer. That limitation is deliberate until direct upload authorization is designed and tested.

## Validation and security flow

Validation is layered. Filename extension and declared metadata are policy inputs, never proof. The server verifies chunk digests, final digest, magic bytes, declared-vs-detected MIME consistency and format-specific structure. Malware scanning is mandatory for readiness; scanner failure or unavailability is fail-closed.

Infected or suspicious assets are quarantined. Quarantined assets cannot become ready, cannot satisfy Module 09 readiness and cannot be delivered.

## Processing flow

`MediaProcessingJob` uses a deterministic idempotency key per asset/job type. Attempts are bounded. Image processing uses Pillow and writes a separate thumbnail object. PDF processing uses pypdf for structural parsing and page metadata. Video processing currently fails closed because no isolated FFmpeg worker or managed provider is configured.

## Delivery flow

Delivery is private by default. A successful authorization returns a short-lived application-signed token scoped to asset, storage object, user and role. The delivery endpoint resolves the token, rechecks current asset state and streams the object without exposing the storage key.

Protected original delivery is fail-closed. Upload ownership is intentionally insufficient. A future Entitlements/Reader/Player service must provide trusted authorization; explicit `media.assets.protected_delivery` is reserved for controlled operational access.

## Failure recovery

PostgreSQL preserves upload and job state across worker restarts. Cleanup expires abandoned upload sessions and aborts staging uploads. Reconciliation detects missing provider objects and unreferenced/orphan provider objects in report-only form. Stale running jobs are marked failed by a recovery task. Redis loss does not destroy authoritative media state.

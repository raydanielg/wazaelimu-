# Media Data Dictionary

## UploadSession

Represents one resumable transfer. Important fields: UUID identity, uploader user, owner type/reference, purpose, asset type, original/normalized filename, declared and detected MIME, expected/detected size, checksum algorithm/value, provider upload reference, private staging key, chunk size/count, received count/bytes, lifecycle status, idempotency key, expiry/activity/completion/failure timestamps and failure code.

Authoritative states include initialized/authorized/uploading/paused/completing/uploaded/validating/processing/completed/failed/cancelled/expired. Completed, cancelled, expired and failed sessions reject further writes.

## UploadPart

Represents one chunk. Important fields: upload session, unique part number, expected/actual bytes, SHA-256 checksum, provider part reference, status, receive/verification timestamps. A unique constraint prevents duplicate logical part numbers.

## MediaAsset

Canonical logical media asset. Important fields: stable public identity, owner type/reference, uploader, asset type, filenames, detected MIME, extension, byte size, checksum, storage provider, primary storage object reference, security status, processing status, lifecycle status, safe metadata, quarantine/deletion timestamps.

No file bytes, permanent URLs or storage credentials are stored. Original files are private.

## StorageObject

Physical object reference. Important fields: media asset, provider, container reference where applicable, server-generated private key, object role, provider version reference, byte size, checksum, encryption/storage state, verification/deletion timestamps.

Roles include original, sanitized original, processed, thumbnail, preview, subtitle, transcript, HLS manifest/segment and generated document. Not every role is implemented at launch.

## MediaRendition

A derivative of a source asset. Important fields: source asset, rendition type, controlled profile code, storage object, MIME, dimensions, duration, bitrate/codec, size/checksum and processing status. Only ready renditions may be served.

## MediaProcessingJob

Asynchronous work state. Important fields: media asset, job type, profile, state, attempts/max attempts, priority, correlation/idempotency keys, start/completion/failure times and safe error fields. Processing uses deterministic idempotency and bounded attempts.

## MediaScanResult

Scanner evidence. Important fields: media asset, scanner name/version, scan type, status/result code, threat category, scan/completion timestamps, safe metadata and correlation ID. Dangerous payloads and raw scanner internals are not stored.

## MediaQuarantineRecord

Containment workflow. Important fields: asset, reason, security classification, status, detection/quarantine/release times, releasing user, resolution reason and audit reference. Active quarantine blocks readiness and delivery.

## MediaProfile

Controlled processing profile. Important fields: code, name, media type, JSON configuration, status and version. Profiles cannot contain secrets or arbitrary shell commands.

## MediaProviderEvent

Provider callback receipt. Important fields: provider code, unique provider event ID where available, type, asset reference, signature verification flag, event/receive/process timestamps, safe payload and correlation ID.

## MediaAccessAudit

Access evidence for issued/denied delivery and administrative inspection. It stores actor, asset, action, outcome, reason and safe context, not complete tokens or signed URLs.

## MediaEvent

Durable local domain event for upload, asset, scan, processing, rendition, readiness, archive/deletion and delivery events. Payloads exclude secrets, object keys, full signed URLs and file contents.

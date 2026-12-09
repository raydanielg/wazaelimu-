# Media API

Base namespace: `/api/v1/`. Responses use the platform envelope. Error responses use safe codes and must not expose storage keys, credentials or scanner internals.

## Upload endpoints

| Method/path | Purpose | Authorization |
|---|---|---|
| `POST media/uploads/` | initiate an upload session | `media.upload.create` plus valid Module 05 ownership |
| `GET media/uploads/` | list caller's upload sessions | `media.upload.read_own` |
| `GET media/uploads/{id}/` | inspect caller's session | ownership plus `media.upload.read_own` |
| `GET media/uploads/{id}/parts/` | list accepted chunks | ownership plus `media.upload.read_own` |
| `POST media/uploads/{id}/parts/` | upload one base64 chunk | ownership plus `media.upload.resume_own` |
| `POST media/uploads/{id}/complete/` | assemble and validate upload | ownership plus `media.upload.resume_own` |
| `POST media/uploads/{id}/resume/` | retrieve resumable instructions/state | ownership plus `media.upload.resume_own` |
| `POST media/uploads/{id}/cancel/` | cancel and clean staging | ownership plus `media.upload.cancel_own` |

Initiation accepts filename, declared MIME, byte size, checksum, asset type, purpose, owner reference and optional idempotency key. Repeated identical idempotency keys return the existing session for the same uploader.

Part upload expects `part_number`, base64 `data` and optional SHA-256 `checksum`. Non-final chunks must use the negotiated chunk size. Identical retries are idempotent; conflicting duplicates are rejected.

## Asset endpoints

| Method/path | Purpose | Authorization |
|---|---|---|
| `GET media/assets/{id}/` | safe asset metadata | owner `media.assets.read_own` or admin read |
| `GET media/assets/{id}/status/` | compact readiness projection | owner/admin |
| `GET media/assets/{id}/renditions/` | ready/failed rendition metadata | owner/admin |
| `POST media/assets/{id}/access/` | issue scoped delivery token | rendition owner/preview permission; original additionally requires protected delivery authority |
| `POST media/assets/{id}/download/` | alias of access issuance | same |
| `GET media/assets/{id}/preview/` | issue thumbnail preview token | owner/admin preview authorization |
| `POST media/assets/{id}/archive/` | archive owned asset | `media.assets.archive_own` |

Asset API serializers intentionally omit private object keys, bucket names, storage credentials and permanent URLs.

## Delivery endpoint

`GET media/delivery/{token}/` streams the object referenced by a short-lived signed token. The token embeds asset ID, object ID, role and issuing user ID; resolution rechecks token expiry and current lifecycle/security state. Cross-user token use is denied when an authenticated user is present.

## Administrative endpoints

| Method/path | Purpose |
|---|---|
| `GET admin/media/assets/` | administrative asset inventory |
| `GET admin/media/jobs/` | processing-job inventory |
| `GET admin/media/quarantine/` | safe quarantine metadata |
| `POST admin/media/assets/{id}/rescan/` | trigger a rescan |
| `POST admin/media/quarantine/{id}/release/` | release only after a latest clean scan |

Administrative endpoints use Module 03 permissions. Quarantine release requires `media.quarantine.release`; ordinary creators cannot release their own infected/suspicious assets.

## Provider callbacks

`POST media/webhooks/{provider_code}/` accepts configured provider callbacks. The implementation verifies an HMAC SHA-256 signature using `MEDIA_PROVIDER_WEBHOOK_SECRETS`, enforces a timestamp tolerance, deduplicates provider event IDs and stores redacted safe payloads. Webhooks never grant entitlements or publish resources.

## Error behavior

Typical error codes include validation failure, permission denied, not found, expired session, checksum mismatch, MIME/signature mismatch, asset not ready, quarantined asset and invalid/expired delivery token. Error payloads are deliberately generic where detailed scanner or storage internals would expose sensitive information.

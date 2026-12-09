# Media RBAC

Module 10 registers 22 permissions through Module 03 rather than implementing its own RBAC.

## Upload

- `media.upload.create`
- `media.upload.read_own`
- `media.upload.resume_own`
- `media.upload.cancel_own`

## Assets and delivery

- `media.assets.read_own`
- `media.assets.read_admin`
- `media.assets.manage_own`
- `media.assets.archive_own`
- `media.assets.preview`
- `media.assets.download`
- `media.assets.protected_delivery`

## Security operations

- `media.scanning.read`
- `media.quarantine.read`
- `media.quarantine.release`
- `media.assets.rescan`
- `media.processing.retry`

## Storage operations

- `media.storage.health.read`
- `media.storage.reconcile`
- `media.storage.cleanup`

## Administration

- `media.admin.read`
- `media.admin.manage`
- `media.profiles.manage`

Administrator and super-administrator roles receive the full media permission set during bootstrap. Creator receives upload and owned asset/preview permissions. Object ownership is independently validated through Module 05 creator/publisher records. Protected original delivery additionally requires `media.assets.protected_delivery`; upload ownership alone is not sufficient.

Quarantine release requires explicit permission and a latest clean scan. Sensitive administrative permissions inherit Module 03 security-context behavior such as MFA/recent authentication where configured for privileged roles.

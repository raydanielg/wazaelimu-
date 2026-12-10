# Module 15 — Reader & Player

## Implemented

- UUID-backed reader/player sessions, version-specific learning progress, idempotent progress events, and a durable consumption outbox.
- PDF reader sessions only. The service checks Module 14 `read` access, resolves the exact published version and its `original_content` asset, requires clean/ready PDF metadata, then asks Module 10 for a short-lived delivery token.
- Module 10 rechecks entitlement when the signed delivery token is redeemed. The `read` role is inline/no-store; the separate download authorization requires Module 14 `download`.
- Progress requires a valid PDF page, unique client event ID, increasing per-session sequence, and the expected server progress version. Stale cross-device updates conflict rather than silently overwriting newer progress.
- Continue Learning is owner-scoped and rechecks resource availability and entitlement before marking a resource resumable.
- Session expiry task and dry-run command: `python manage.py expire_consumption_sessions` (apply with `--apply`).
- RBAC permissions, audit events, API throttles, OpenAPI annotations, and API routes under `/api/v1/`.

## Current capabilities and explicit gaps

- Reader support is PDF only. EPUB upload validation exists in Module 10, but no EPUB renderer/spine/page metadata is configured; Module 15 rejects it as unsupported.
- Module 10 accepts MP4 uploads but its processing path fails closed as `video_processing_provider_unavailable`. FFmpeg and managed-provider adapters are non-operational; no HLS, captions, adaptive bitrate, or signed playback provider exists. Player configuration reports unavailable; authorized start attempts are recorded as failed and return 503. No playback URL is fabricated.
- PDF delivery streams the full document inline. This is not DRM and cannot prevent saving/copying; deployments needing enforced reader-only access require page/chunk rendering from Module 10.
- Embed configuration has no authoritative owner or policy contract. Embed endpoints are intentionally not implemented.
- No completed-learning policy is configured; PDF position percentage is a resume location, not verified completion. Video progress/heartbeat is not accepted without trusted provider attestation.
- Durable consumption outbox records are created, but the repository has no shared analytics/event-bus consumer contract. Notifications are not involved.
- The Next.js frontend and Flutter shell contain no reader/player consumer integration; neither client was changed or tested.

## API

- `GET /api/v1/resources/{resource_id}/reader/configuration/?resource_version_id=...`
- `POST /api/v1/resources/{resource_id}/reader/sessions/`
- `GET /api/v1/reader/sessions/{session_id}/`
- `PATCH /api/v1/reader/sessions/{session_id}/progress/`
- `POST /api/v1/reader/sessions/{session_id}/pause|resume|close/`
- Player configuration/session/heartbeat/close routes report or enforce provider unavailability.
- `GET /api/v1/me/learning/progress/`, `/continue/`, `/recently-opened/`, `/completed/`, and `/progress/{resource_id}/`
- `POST /api/v1/resources/{resource_id}/download/authorization/`
- MFA/recent-auth protected operations: `GET /api/v1/admin/reader-player/sessions/` and `POST /api/v1/admin/reader-player/sessions/{reader|player}/{session_id}/revoke/`

All sessions and progress endpoints use the authenticated user; client-supplied owner IDs are not accepted. Protected delivery never returns storage keys.

## Data and operations

Migration: `reader_player.0001_initial`. Models: `ReaderSession`, `PlayerSession`, `LearningProgress`, `ProgressEvent`, and `ConsumptionOutboxEvent`. Constraints enforce progress identity, event/sequence idempotency, valid position ranges, and session expiry ordering.

The idle-session command is dry-run by default and updates status only with `--apply`; it does not delete session or progress history. `READER_PLAYER_IDLE_SECONDS` and `READER_PLAYER_MAX_SESSION_SECONDS` control session lifetime.

## Readiness

`PARTIALLY IMPLEMENTED`. PDF reader sessions and progress are implemented and tested; operational video playback, EPUB rendering, embed policy, completed-learning semantics, analytics delivery, PostgreSQL concurrency verification, and client integration remain outstanding. See `DELIVERY_STATUS.md`.

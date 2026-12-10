# Module 15 Repository Audit

## Implementation map

| Concern | Existing source of truth / contract | Module 15 use |
|---|---|---|
| Identity | `identity.User`, JWT/session authentication, `IsAuthenticated` | Session owner always comes from `request.user`; no client owner IDs |
| RBAC | `apps.access_control` permission catalog and `Module03AuthorizationAdapter` | Add customer and consumption-operations permissions |
| Resource/version | `Resource`, `ResourceVersion`, `ResourceMediaReference`, `ResourceEvent` | Resolve exact published version and `original_content` media reference |
| Media/storage | `MediaAsset`, `StorageObject`, `MediaRendition`, `MediaDeliveryService` | Request short-lived Module 10 token; never read or return private object keys |
| Entitlement | `EntitlementAccessService` | Fresh `read`, `stream`, or `download` decision on session creation and protected delivery |
| Moderation | `TakedownCase` via `ResourceIntegration.availability` | Deny consumption when the current version/resource is restricted |
| API/errors/schema | DRF, common response envelope, correlation middleware, `drf-spectacular` | Add versioned APIs, throttles, validation and response schemas |
| Audit/events | `ConfigurationAuditEvent`; Module 10 `MediaEvent` is not a shared consumption bus | Add consumption-specific durable event outbox and audit adapter |
| Async | Existing Celery/Redis and `CELERY_BEAT_SCHEDULE` | Expire idle sessions; no notification dependency |
| Clients | Next.js app has no reader/player API/client; Flutter `lib/main.dart` is a starter shell | No frontend/mobile integration is claimed or changed in this increment |

## Findings and capability boundaries

- No existing reader, player, durable learning-progress, resume, or consumption-session model/API was found.
- Module 10 accepts PDF and EPUB ebook uploads. PDF processing records `page_count`; EPUB validation exists, but there is no EPUB renderer/spine extraction contract.
- Protected media delivery is through `MediaDeliveryService` and a signed, short-lived delivery token. Its existing public delivery response is `attachment`; no page/chunk service exists. Module 15 therefore supports secured inline PDF delivery but does not claim DRM or copy prevention.
- Video processing deliberately fails closed as `video_processing_provider_unavailable`. The FFmpeg and managed-provider adapters report unavailable; no HLS manifest, playback provider, signed playback session, or operational caption pipeline is configured. Player session attempts must fail safely rather than return invented URLs.
- `ResourceMediaReference.media_role="original_content"` is the published source-content relationship. Resource version and takedown state are authoritative and must be rechecked.
- Module 14 is authoritative for access. Module 15 must not write entitlements or use My Library visibility as authorization.
- No existing `ReaderPreference` store was identified during the audit; reader preferences are deferred rather than duplicating general profile preferences.

## Risks and migration notes

- New tables are additive UUID-backed models with owner/resource/session indexes, uniqueness constraints, and no destructive data migration.
- PostgreSQL is the intended database. SQLite can validate model/API behavior but cannot establish production row-lock/concurrency semantics.
- Read-only PDF delivery is inline and entitlement-gated, not DRM; a browser can still save content. Download remains a separately checked `download` permission.
- Playback, EPUB rendering/progress, embed policy, playback-token signing, captions, adaptive bitrate, and provider revocation depend on capabilities or product configuration that do not currently exist.
- Existing dirty work in Commerce, Payments, Entitlements, Media Management, settings, and welcome-page files is preserved; this module does not rewrite their ownership models.

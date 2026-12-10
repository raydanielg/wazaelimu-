# Module 16 — Sharing & Embedding

## Ownership and authorization

Module 09 remains authoritative for resource identity, current version, publication status, canonical slug and `ResourceSlugHistory`. Public metadata is resolved from the published version snapshot. The Module 14 resource-availability integration is used to reject non-public resources and active Module 11 takedowns. Creator/publisher writes require Module 03 permission plus Module 09 ownership validation. Module 16 creates no resource, slug, purchase, entitlement, storage or playback-token authority.

Sharing and embedding are independent. Sharing defaults on only when an eligible public resource is first resolved or reconciled; an owner/admin can disable it. Embed configuration defaults disabled. Share links never authorize paid reading, streaming or downloads.

## Implemented APIs and behavior

- `GET /api/v1/public/resources/{resource_id}/share/`
- `GET /api/v1/public/resources/{resource_id}/social-preview/`
- `GET /api/v1/public/share/{slug}/resolve/` — uses Module 09 current/legacy slug records and returns the current canonical URL; callers redirect to it. It does not accept redirect destinations.
- Creator routes: `/api/v1/creator/resources/{resource_id}/sharing/`, `/canonical-link/`, `/embed/`, `/embed/code/`, `/embed/domains/`, and `/embed/domains/{domain_id}/`.
- Public embed routes: `/api/v1/embed/resources/{resource_id}/configuration/`, `/frame/`, `/sessions/`, `/api/v1/embed/sessions/{session_id}/`, `/refresh/`, and `/close/`.
- Admin lists, configuration detail, disable/restore operations and embed security-event review use Module 03's sensitive RBAC permissions. Enforcement requires a reason and is recorded in append-only history and the existing configuration audit log.
- `POST /api/v1/creator/resources/{resource_id}/embed/code/` currently generates code only for a configured public metadata card. The code has no media URL, token, script, or client-supplied attributes. The iframe response has CSP `frame-ancestors`, `nosniff`, no-referrer, and no-store headers.
- Social-preview API emits Open Graph/Twitter key names from sanitized public version metadata. It emits a public HTTPS fallback image only when `SHARING_FALLBACK_IMAGE_URL` is explicitly configured. No private cover/asset reference is returned as a URL.

## Embed modes and fail-closed behavior

- `metadata_card`: implemented as a static, accessible iframe card and canonical resource link.
- `public_preview`: configuration can be stored, but runtime denies with `PREVIEW_NOT_AVAILABLE`. Module 10 has no public preview delivery contract for a paid resource; no source media is exposed.
- `paid_authenticated`: PDF reader session orchestration delegates to Module 15, which rechecks Module 14 `read` entitlement and uses Module 10 delivery. A separate embed binding stores only the Module 15 session UUID, owner, origin host and expiry. Video/streaming remains unavailable because Module 15 has no operational provider.
- `domain_restricted`: exact normalized hostname allowlist, HTTPS origin (local HTTP only in DEBUG), no wildcard/IP/URL entries; ownership verification is not implemented and entries remain `unverified`. This is defense in depth, not authentication.
- `disabled`: public iframe/config/session paths deny. The share page/API can remain active independently.

The paid embed API requires the viewer's existing authenticated session; cross-site browser cookie/CORS behavior and a production iframe client are not implemented. Domain-restricted sessions bind refresh to the original normalized host.

## Configuration and operations

- `SHARING_PUBLIC_BASE_URL` defaults to existing `FRONTEND_BASE_URL`; production requires an HTTPS origin. Canonical web path is `/resources/{current_slug}`.
- `SHARING_EMBED_BASE_URL` should be set to the public API origin in production. If unset, embed-code generation returns 503 in production; development may use the request host.
- `SHARING_FALLBACK_IMAGE_URL` is optional and accepted only as a credential-free HTTPS URL.
- Public metadata/iframe responses use `Cache-Control: no-store`, so this module has no stale internal cache to invalidate. It cannot purge independent crawler/CDN caches.
- `python manage.py reconcile_sharing_configurations` is a read-only dry run. Use `--apply` to create missing defaults for eligible public resources; it does not delete or rewrite existing settings.
- Share/embedding configuration and security events are durable; the sharing outbox is not yet connected to a common analytics dispatcher.

## Data model

Migration `sharing_embedding.0001_initial` adds `ShareConfiguration`, `EmbedConfiguration`, `EmbedAllowedDomain`, append-only configuration/security history, `EmbedRuntimeSession` (a Module 15 reference, not a playback session), and `SharingOutboxEvent`. UUID resource/session references preserve ownership boundaries. Constraints enforce unique per-resource configuration, unique normalized domains, valid mode combinations, and event idempotency.

## Frontend contract and known gaps

The current Next.js app has no resource route, server-rendered Open Graph metadata page, or iframe runtime; Flutter sharing/deep-link consumption was not changed. Public JSON endpoints provide canonical URL and social metadata for future SSR/client use, but JSON alone is not sufficient for social crawlers. No public image rendition/delivery contract exists. Until those integrations and a Module 10 public preview capability are available, this module is not production-ready.

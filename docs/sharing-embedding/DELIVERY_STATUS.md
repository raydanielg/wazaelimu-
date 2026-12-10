# Module 16 Delivery Status

## Verification

- 42 tests passed: 8 Module 16 tests, Reader Player tests, and Module 10 media tests. No failures or skips.
- Ruff, compile checks, Django system check, migration drift check and `git diff --check` passed.
- OpenAPI validation: 0 errors. The full existing API schema reports 68 warnings / 65 unique warnings, predominantly existing operation-ID collisions.
- Tests ran with SQLite; PostgreSQL constraint/locking behavior, production deployment, browser third-party-cookie behavior and load/abuse testing were not verified.

## Integration status

- Module 09: public resource/version snapshot and current/legacy slug resolution reused; no new resource/slug authority.
- Module 10: protected PDF delivery is delegated through Module 15. There is no public preview or social-image delivery adapter, so no private asset reference is emitted as a URL.
- Module 11: active resource/version takedowns block public sharing and embed configuration.
- Module 14: paid reader embed checks are delegated to Module 15, which requests fresh read access. A Module 16 paid embed was not end-to-end tested independently.
- Module 15: paid PDF embed orchestration creates/refreshes/closes the Module 15 reader session and stores only a binding reference. Video playback remains unavailable.
- Module 03/05: creator/publisher ownership plus RBAC used for writes; admin operations are separately permissioned and audited.
- Next.js / Flutter: no implementation or client tests. The existing Next.js application has no dynamic resource page or SSR social metadata.
- Event infrastructure: append-only security/configuration events and a transactional outbox exist; no analytics dispatcher is connected.

## Security coverage and gaps

- Tested: current/legacy slug resolution, takedown hiding, disabled-share behavior, share/embed independence, exact normalized domain matching, rejection of wildcard/path/IP/user-info origins, iframe CSP, iframe code escaping/no media URLs, and credential/non-HTTPS base URL rejection.
- Implemented but not fully tested: creator-vs-owner IDOR, administrative RBAC, authenticated Module 15 session refresh/close, token expiry/revocation, provider failure handling, cache poisoning, and PostgreSQL concurrency.
- The allowlist is not domain ownership verification. Origin/Referer is defense in depth and never substitutes for identity or entitlement.
- Social metadata is a JSON API projection, not crawler-consumable HTML. The frontend SSR route is outstanding. Image metadata is omitted unless a configured public HTTPS fallback exists.
- Public preview and video embed fail closed. No DRM or anti-copy guarantee is claimed.

## Classification

`PARTIALLY IMPLEMENTED`

Production readiness requires a Next.js canonical/share page with server-rendered metadata, public image/preview delivery owned by Module 10, a real video provider, a production iframe client and authenticated cross-site session design, analytics dispatch, PostgreSQL/browser/security regression tests, and deployment configuration for the public API/embed origins.

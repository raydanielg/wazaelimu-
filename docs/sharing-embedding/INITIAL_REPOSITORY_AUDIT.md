# Module 16 Repository Audit

## Reusable ownership and integration points

| Concern | Existing owner and code | Module 16 integration |
|---|---|---|
| Resource/public availability | Module 09 `Resource`, `ResourceVersion`, `ResourceMediaReference`, `ResourceSlugHistory`; `PublicResourceSlugView` resolves current and legacy slugs | Read current resource/version and slug history; never create a slug authority |
| Public metadata | Module 09 `ResourceVersion` snapshots and `ResourceIntegration.availability` expose title/format/thumbnail reference | Project approved, public metadata only; do not return IDs as media URLs |
| Creator/publisher ownership | Module 09 `ResourceService.ownership.validate`; Module 05 CreatorProfile/PublisherMembership | Use ownership service plus Module 03 permission for all creator writes |
| Moderation | Module 11 `TakedownCase` (`resource_id`, optional `resource_version_id`, `restriction_status`) | Deny public share/preview/embed on active restriction |
| Media | Module 10 owns `MediaAsset`, renditions and signed delivery | Existing Module 10 has no public OG-image/preview delivery contract; never expose source/storage keys |
| Entitlements | Module 14 `EntitlementAccessService` | Delegate paid embed decisions; no local ownership decisions |
| Reader/player | Module 15 owns sessions; PDF reader exists; video provider is unavailable and start fails closed | Invoke Module 15 service for paid reader/player session; no parallel session or token |
| APIs/auth/RBAC | DRF standard responses, JWT authentication, `Module03AuthorizationAdapter`, drf-spectacular | Add public/creator/admin routes and permission catalog entries |
| Events/audit/cache | Append-only `ConfigurationAuditEvent`, app-specific outboxes, Redis cache | Add immutable config/security history; no common share analytics consumer contract found |
| Frontend | Next.js currently has a login/landing page only; no resource route/SEO metadata/embed runtime; Flutter remains starter | Backend API contract only in this increment; social crawler/Next.js/Flutter integration remains an explicit gap |

## Gaps, risks, and sequence

- Existing slug route is `/api/v1/resources/slug/<slug>/`; it returns a resource but does not produce a canonical web redirect. `ResourceSlugHistory` maps `old_slug` to a resource and must remain authoritative.
- `FRONTEND_BASE_URL` is the only existing public application URL setting. New share URLs must be derived from validated configuration and use HTTPS in production; no production hostname is hardcoded.
- Module 10's existing asset preview endpoint is owner/permission gated; there is no public preview-image or public preview-video delivery contract. Module 15's video delivery provider is also unavailable. Mode 1 metadata is supportable; public preview and paid video runtime must fail closed until their upstream contracts exist.
- Current front-end has no Next.js metadata page or embed route. JSON metadata APIs alone do not guarantee social crawlers receive Open Graph tags.
- Additive UUID configuration tables are low migration risk; existing resources need lazy/default configuration behavior rather than an unsafe bulk backfill. Public metadata must be resolved dynamically to avoid stale data after takedown/slug changes.
- Implementation sequence: create config/history models; resource/ownership/domain services; public and creator APIs; mode/policy evaluation and code generation; Module 15 runtime delegation; admin/audit operations; security/integration tests and docs.

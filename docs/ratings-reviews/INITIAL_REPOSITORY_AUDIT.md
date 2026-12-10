# Module 17 Initial Repository Audit

## Existing components

| Concern | Existing owner/code | Module 17 use |
|---|---|---|
| Identity | Module 02 `AUTH_USER_MODEL`, active account/session checks | Use authenticated user FK; never accept author identity from payload |
| Permissions | Module 03 catalog contains `ratings.ratings.create`, but no review API exists | Add customer, creator-read, and sensitive review-admin permissions |
| Privacy | Module 04 `ProfilePrivacySetting` defaults to private, undiscoverable, and hidden display name; `ProfileService.public_projection` honors those controls | Anonymous label by default; display name only via public projection |
| Resource | Module 09 `Resource`, `ResourceVersion`, `ResourceContributor`, public/published detail APIs | Keep UUID references; validate current published availability/version |
| Creator ownership | Module 05 profiles and publisher memberships; Module 09 `ResourceService.ownership` | Reject author conflicts tied to the resource's creator/publisher |
| Commerce/payment | Module 12 immutable `OrderItem` resource snapshot, `Order` paid timestamps/status and captured payment references; Module 13 captured `PaymentAttempt` | Independently confirm order item/customer and captured attempt for a purchase entitlement |
| Eligibility | Module 14 active `Entitlement` and `EntitlementAccessService` read decision; grant sources include purchase, institutional license, approved free access, manual and replacement | Require current `read` or `stream` access plus accepted grant-source evidence; never trust frontend purchase claims |
| Moderation | Module 11 `ModerationCase` requires resource version/submission and its `DecisionService` synchronizes Module 09 submissions; it has no review target contract. `ModerationEvent` can record generic review events. | Keep review lifecycle in Module 17, send actions/events to Module 11 event/audit infrastructure; do not create fake resource submissions or mutate resource moderation state |
| Event/outbox | Commerce, Payments, Entitlements and Reader/Player have module-owned outboxes | Add a Module 17 transactional outbox; no common analytics dispatcher found |
| Analytics/trending | No `analytics`/`trending` Django app or `rating_submitted` consumer was found. The referenced `modules design/md2.md` is empty (0 bytes). | Emit privacy-minimized validated outbox signals; do not build rankings |
| Tests/API | Django REST Framework, standard responses/pagination, drf-spectacular, PostgreSQL-targeted tests | Follow existing patterns and add SQLite test verification plus note PostgreSQL gaps |

## Missing capabilities and risks

- No rating, review, review report, revision, rating aggregate, integrity flag, or review moderation APIs/models existed.
- Existing `ratings.ratings.create` RBAC permission was unused. Module 11 cannot directly moderate reviews without an approved general target contract; review-specific lifecycle decisions will be RBAC-gated and recorded through `ModerationEvent`, while public content remains pending until moderation.
- `EntitlementAccessService` must be enabled by the Module 14 feature flag and returns an authoritative read decision; purchase evidence needs separate cross-checks against Commerce and Payments.
- Refund/entitlement retention decisions are owned by Module 14. New submissions follow current active entitlement and original trusted capture; existing published reviews are not deleted if access later changes. Product policy for post-refund rating eligibility remains open.
- Public student identity remains anonymous unless Module 04 privacy explicitly allows a public display name. The platform has no age/guardian-consent service, so this module does not infer age or expose profiles.
- `modules design/md2.md` contains no SRS content. FR-MKT-02, `rating_submitted`, Top Rated, and integrity requirements are traced from the user-provided implementation brief; no trending consumer contract was found.
- Additive cross-module UUID references avoid duplicated models. Unique user/resource review and idempotency constraints require migration validation on PostgreSQL before production.

## Initial policy defaults

- One logical review per user/resource; 1–5 whole-star ratings.
- Qualifying grant sources: purchase with verified captured payment, institutional license, and approved free access. Manual/replacement grants are not eligible by default.
- Eligibility requires an active Module 14 access decision for current read or stream access.
- Rating-only submissions can publish after eligibility/integrity validation. Written text and medium/high-risk ratings remain pending moderation; publication is a Module 03-authorized action and creates Module 11 moderation events.
- All edits create immutable revisions and return content to pending moderation. Deletion is a soft removal preserving history.
- Aggregates include published/eligible reviews only; suspicious signals are for investigation, not automatic account sanctions.

These defaults are conservative implementation choices pending product/legal approval; see `DELIVERY_STATUS.md`.

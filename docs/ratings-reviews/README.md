# Module 17 — Ratings and Reviews

Module 17 stores verified customer ratings and written reviews. Module 09 retains resource ownership; Module 02 retains identity; Module 03 controls authorization; Module 04 controls public profile visibility; Module 12/13 retain purchase/payment facts; Module 14 remains the entitlement authority; and Module 11 remains the platform moderation event owner.

## API contract

- `GET /api/v1/public/resources/{resource_id}/ratings/summary/`
- `GET /api/v1/public/resources/{resource_id}/reviews/?ordering=-published_at|rating_high|rating_low&page=1&page_size=25`
- `GET /api/v1/public/resources/{resource_id}/reviews/{review_id}/`
- `POST /api/v1/me/resources/{resource_id}/reviews/`
- `GET /api/v1/me/reviews/`, `GET|PATCH|DELETE /api/v1/me/reviews/{review_id}/`
- `POST /api/v1/reviews/{review_id}/reports/`, `GET /api/v1/me/review-reports/`
- `GET /api/v1/creator/resources/{resource_id}/ratings/summary/`
- `GET /api/v1/creator/resources/{resource_id}/reviews/`
- `GET /api/v1/admin/reviews/`, `/reported/`, `/flagged/` (use status/flagged query filters)
- `POST /api/v1/admin/reviews/{review_id}/moderate/`
- `GET /api/v1/admin/ratings/integrity-events/`
- `POST /api/v1/admin/ratings/integrity-events/{event_id}/resolve/`
- `POST /api/v1/admin/ratings/{resource_id}/rebuild-summary/`

Customer create/update endpoints require an `Idempotency-Key` header or `idempotency_key` field. A repeated identical request replays the logical result; key reuse with changed content conflicts. Clients cannot set verification, status, risk, author or aggregate fields.

Public summaries include `average_rating` as a two-decimal string, eligible rating count, five-star distribution, verified count, and last calculation timestamp. Resource detail and historical-slug resource detail responses also include `rating_summary`. Rating-only submissions publish immediately after eligibility and integrity checks; written submissions remain pending moderation. Updates preserve revisions and default to re-moderation. Delete is a soft removal.

## Eligibility and verification

The backend asks Module 14 for active `read` or `stream` access against the current published resource version. Default qualifying grant sources are purchase, institutional license and approved free access. Purchase grants are cross-checked against the customer-owned Module 12 order, matching immutable resource OrderItem, and a captured Module 13 payment attempt. The public label is derived from that evidence, never from client input. Entitlement revocation prevents new submissions/edits but does not erase a previously published review.

`ratings.eligible_grant_sources`, `ratings.scale_max` (3, 4 or 5), `ratings.submission_burst_threshold`, `reviews.text_enabled`, and `reviews.edit_requires_moderation` are optional core `PlatformSetting` overrides. Optional grant sources `authorized_manual_grant` and `replacement_entitlement` map to `Approved interaction`, but are excluded unless explicitly enabled. Defaults are conservative and are not a substitute for product/legal approval.

## Moderation and privacy

Review lifecycle is limited to pending moderation, published, rejected, hidden and removed. Admin transitions require Module 03 permissions and a reason. Module 17 sends review lifecycle/report events to Module 11's generic `ModerationEvent` stream; it does not create fake resource submissions or change Module 09 publication state. Module 11's current checklist/assignment decision service has no review target contract, so this bounded integration is not a full assigned-reviewer/case workflow. No appeal endpoint or creator-reply feature is provided.

Reviews contain plain text only; markup, external links and email addresses are rejected. Reviewers display as `Anonymous customer` unless Module 04 explicitly permits a discoverable public profile display name. Public serializers do not expose user IDs, contact details, eligibility references, risk scores, or moderation notes. No age/guardian-consent service exists, so conservative anonymity is used without asserting age verification.

## Integrity, aggregation and events

One logical review per user/resource is enforced by a database uniqueness constraint. Risk signals include rapid submissions, exact repeated text and phone-like text. Risk flags do not ban accounts or automatically remove ratings. IP/device fingerprint correlation is intentionally absent.

The summary is a rebuildable PostgreSQL projection over published reviews with valid eligibility records. It uses decimal averages rounded half-up to two decimals and database constraints enforce distribution/count consistency. Rating lifecycle and summary events are written to the Module 17 outbox in the same transaction. No analytics/trending consumer is present in this repository; the outbox is the future integration contract, not evidence of an active Top Rated ranking.

Outbox event types include `rating.submitted`, `rating.updated`, `rating.summary_updated`, `review.submitted`, `review.updated`, `review.reported`, `review.published`, `review.hidden`, and `review.removed`. Event IDs and idempotency keys are stable; server timestamps and correlation IDs are stored. Payloads exclude review text, user identity, order/payment references and integrity risk signals. Module 11 receives generic `ugc_review.*` events with review/resource references and required decision reasons.

## Permission matrix

- Customer: `ratings.ratings.create`, `reviews.reviews.manage_own`, `reviews.reports.create`.
- Creator/publisher: `reviews.creator.read`, with Module 09 ownership checked per resource.
- Review moderator: `reviews.admin.read` and `reviews.admin.moderate`; these permissions require MFA/recent authentication in Module 03.
- Integrity/operations staff: `ratings.admin.integrity` and `ratings.admin.reconcile`; these permissions require MFA/recent authentication.
- Module 07 notification delivery is not involved.

## Operations

- `python manage.py rebuild_rating_summaries` lists the rebuild scope without writing.
- `python manage.py rebuild_rating_summaries --resource-id <uuid> --apply` rebuilds one resource.
- `python manage.py rebuild_rating_summaries --apply` rebuilds all resources represented in reviews.
- `python manage.py reconcile_rating_summaries` performs read-only comparison.
- `python manage.py reconcile_rating_summaries --apply` rebuilds projections during reconciliation.
- `python manage.py inspect_rating_integrity --status open --limit 100` lists signals without mutation.

These commands preserve review, revision, report and event history. Verify the migration and uniqueness/index behavior on PostgreSQL before deployment.

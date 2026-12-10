# Module 17 Delivery Status

## Classification: PARTIALLY IMPLEMENTED

The Django implementation, additive migration, APIs, eligibility integration, aggregate projection, moderation event integration and initial tests exist. This is not staging- or production-ready: Module 11 has no general UGC review case contract, there is no analytics/trending consumer, PostgreSQL concurrency verification has not been completed, and product/legal policies remain open.

## Requirement traceability

| Requirement | Status | Evidence / gap |
|---|---|---|
| FR-MKT-02 resource details include ratings | Implemented for aggregate field | Module 09 detail and slug detail append `rating_summary`; existing price remains resource-owned. Creator/preview presentation remains outside Module 17. |
| `rating_submitted` validated event | Implemented | Eligible submissions produce `rating.submitted` outbox records after Module 14 and evidence checks. |
| Top Rated / trending input | Partial | Aggregate and outbox signals exist. No analytics/trending app or consumer is present. |
| Duplicate and suspicious rating controls | Partial | Unique user/resource constraint, idempotency, burst and exact-text signals, self-review rejection. Heuristics do not establish fraud. |
| Public reviewer privacy | Implemented conservatively | Anonymous label by default; Module 04 public display preference is required to expose a display name. |
| Moderation integration | Partial | Review actions create Module 11 `ModerationEvent` records; no assigned reviewer, checklist, appeal or general review-case workflow exists. |
| Rating aggregation/rebuild | Implemented | Decimal projection, distribution constraints, dry-run management commands. |

## Database

Migration `ratings_reviews.0001_initial` creates `ResourceReview`, `ReviewEligibilityRecord`, `ReviewRevision`, `RatingSummary`, `ReviewReport`, `RatingEvent`, `RatingIntegrityEvent`, and `RatingOutboxEvent`. Constraints enforce one author/resource review, whole-star range 1–5, unique report per author/review, unique revisions, projection totals equal the five buckets, and verified count not exceeding total. Indexes cover public resource/status/date, author history, moderation/risk queues and outbox dispatch. Resource/user references remain module-owned UUID/FK relationships; no duplicate Resource or User model was introduced.

## Open decisions and limitations

- Product/legal must approve eligibility for refunded/retained entitlements, institutional seat changes, free access, replacement/manual grants and whether a published review remains aggregate-eligible after a later entitlement change. Current behavior follows the current active Module 14 decision for new submissions/edits and preserves existing reviews.
- Whole-star scale (default 1–5), written-review moderation, ratings-only immediate publication, edit-to-pending behavior, public identity labels, retention and reason taxonomy need product sign-off.
- The `md2.md` file in `modules design/` is empty; this delivery traces requirements from the supplied Module 17 brief.
- Review moderation lacks Module 11's full assignment/checklist/appeal path. No legal appeal workflow is invented.
- The outbox is durable but no dispatch/analytics consumer is wired. Top Rated ranking is not implemented.
- Risk scoring uses lightweight heuristics only. No correlation by IP/device, no guarantee against collusion, and no automated bans.
- Creator summary is a current aggregate/review list only; no long-term trend analytics or public creator reply is implemented.
- Module 04 has no age/guardian-consent capability. The module uses anonymous defaults but cannot verify age.
- PostgreSQL migration/concurrency testing, actual authorization-role tests, API security suite, external analytics integration, and operational retention/dispatch monitoring remain required.

## Tests

Verified on the configured PostgreSQL test database:

- `pytest apps/ratings_reviews/tests/test_ratings_reviews.py -q`: 20 passed.
- `ruff check` for Module 17 and touched integration files: passed.
- Django `check`: passed.
- `makemigrations --check --dry-run`: no changes detected.
- `spectacular --validate`: 0 errors; 69 warnings remain across the API, including existing duplicate operation IDs.
- `git diff --check`: passed.
- Wider Commerce/Payments/Entitlements regression run: blocked by pre-existing PostgreSQL `FOR UPDATE cannot be applied to the nullable side of an outer join` failures in `OrderCreationService.confirm`; 6 Commerce tests failed and 24 Payments/Entitlements tests errored. Module 12/13/14 files were not changed for this task.

These results are not production or security certification. No concurrency/load, production PostgreSQL migration rehearsal, outbox dispatch, analytics consumer, or full RBAC moderator workflow was validated.

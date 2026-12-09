# Module 05 Data Model

## Creator domain

- `CreatorProfile`: UUID key, one-to-one user, unique creator code/slug, professional public identity, independent verification/application/operational/public statuses, approval/suspension metadata and nullable external payout reference.
- `CreatorApplication`: immutable submission snapshot, state machine, reviewer assignment and decision metadata. Partial unique constraint prevents multiple active applications per applicant.
- `CreatorVerificationCase` and `CreatorVerificationEvidence`: configurable verification workflow and private evidence references. Evidence files are never blobs.
- `CreatorAgreementVersion` and `CreatorAgreementAcceptance`: versioned agreements with content hashes and immutable acceptance records.
- `CreatorStatusHistory`: append-only operational transitions.

## Publisher domain

- `PublisherProfile`: business identity, legal/public names, protected registration/tax fields, verification/application/operational/public statuses and optional Module 06 organization reference.
- `PublisherApplication`, `PublisherVerificationCase`, `PublisherVerificationEvidence`, agreement models and status history mirror the creator workflow with publisher-specific types.
- `PublisherMembership`: publisher/user relationship, type, lifecycle, invitation expiry and scoped RBAC assignment reference. Partial unique constraint prevents duplicate live memberships.

## Supporting domain

`CreatorOnboardingEvent` is the local audit/domain-event record for creator and publisher actions. It stores actor, subject, target, statuses, reason, correlation ID and safe metadata only.

# Module 05 Creator & Publisher Architecture

Module 05 is a domain-isolated Django modular-monolith application in `apps.creators`. It reuses the Module 02 `identity.User`, Module 03 authorization/roles/scopes, Module 01 policies/responses/audit context and Module 04 profiles. It does not create another user, login, generic profile, customer profile, organization registry, notification engine, media store or finance system.

## Boundaries

- CreatorProfile: professional business identity, one per user.
- PublisherProfile: publishing business identity, not a login account.
- PublisherMembership: business relationship metadata; actual authority comes only from scoped Module 03 role assignments.
- Verification evidence: private metadata/reference records only; Module 11 must validate binary assets.
- Payout: nullable external reference only; Module 24 owns payout data.
- Legal organization: optional external reference only; Module 06 owns organizations.

## Approval model

Applications are immutable after submission except controlled change-request resubmission. Submission snapshots are stored. Approval uses row locks, reviewer permissions, self-approval denial, verified evidence, accepted required agreements and transactional Module 03 system-mediated role activation.

## Module 03 integration

A controlled internal `assign_role_as_system`/`revoke_assignment_as_system` path was added to Module 03. It is intended only for trusted server-side domain workflows after their own authorization checks. Module 05 never writes RBAC tables directly. Publisher authority uses the registered `publisher` scope and scoped `publisher_owner`, `publisher_manager` and `publisher_contributor` custom roles.

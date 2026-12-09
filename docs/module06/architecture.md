# Module 06 architecture

## Bounded context

`apps.organizations` owns the organization/institution tenancy hierarchy:

`Organization -> LegalEntity` and `Organization -> Institution -> Branch`.

It also owns business membership records and verification workflow state. It does
not own authentication, platform user profiles, platform RBAC policy evaluation,
publisher/creator onboarding, notification delivery or binary evidence storage.

## Layers

- `models/`: relational aggregates, invariants, encrypted legal identifiers and audit tables.
- `validators/`: reusable field/object validation.
- `policies/`: secure defaults merged with Module 01 platform policies.
- `adapters/`: explicit integration points for Modules 02, 03, 05, 07 and 11.
- `services/`: transactional write workflows and lifecycle transitions.
- `selectors/`: read-only query helpers.
- `api/`: DRF serializers, views and URL routing.
- `tasks/`: Celery maintenance workflows.
- `management/commands/`: bootstrap, verification, hierarchy validation and RBAC backfill.

## Trust boundaries

Every write service performs Module 02 account validation and Module 03 permission
checks before mutation. Membership records are business state only; access is
granted solely by scoped `UserRoleAssignment` rows created or revoked by controlled
server-side workflows. No direct role or permission assignment endpoint exists in
Module 06.

Module 07 and Module 11 are not implemented in this repository. Their adapters fail
closed rather than pretending to deliver notifications, scan files, issue private
URLs or store binary evidence. Controlled non-file evidence references may be
recorded; actual media references are rejected until Module 11 exists.

## Tenancy model

Tenant-aware authorization uses concrete scopes registered in Module 03:

- `organization`
- `legal_entity`
- `institution`
- `branch`

Scope resolvers are registered in `OrganizationsConfig.ready()` and validate that
the target object exists and is not closed. `ScopeDefinition` choices were extended
through the Module 03 migration generated for this integration.

## Concurrency and transactions

Approval, membership, ownership-transfer, suspension and restoration workflows use
transactions and row locks. Database constraints provide the final invariant layer:
one live membership per user/tenant, one pending ownership transfer, one active
primary branch per institution, unique legal identifiers per country, and unique
active application fingerprints.

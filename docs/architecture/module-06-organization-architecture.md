# Module 06 — Organization & Institution Management Architecture

## Scope

Module 06 implements organization tenants, legal entities, institutions, branches,
membership, invitations, ownership transfer, verification, hierarchy and controlled
publisher/creator relationships. It is installed as `apps.organizations` and is mounted
under `/api/v1/` in `config/urls.py`.

The module intentionally does **not** duplicate:

- identity/account verification from Module 02 (`apps.identity`);
- permissions, scopes, role assignments, MFA/recent-authentication enforcement or
  permission caching from Module 03 (`apps.access_control`);
- user profile/contact systems from Module 04;
- creator/publisher profiles from Module 05 (`apps.creators`);
- notifications or media/evidence file storage, which belong to future Modules 07 and 11.

## Core tenancy model

`Organization` is the top-level tenant. An organization can own multiple
`LegalEntity` records and multiple `Institution` records. An institution can own
multiple `Branch` records. `Address` is shared and referenced by organizations,
legal entities, institutions and branches. Address payloads are nested API objects;
the service layer validates and upserts them transactionally.

Important invariants include:

- one active primary branch per institution;
- unique branch code per institution;
- valid branch operational date windows;
- branch activation is blocked when the parent organization/institution is inactive;
- unique live organization/institution membership per user and tenant;
- at least one active owner must remain for organization and institution tenants;
- only one pending ownership transfer per tenant;
- institution names are unique per organization;
- an institution legal entity must belong to the same organization;
- duplicate active onboarding applications are blocked at the database layer.

## Applications and lifecycle

Organization and institution onboarding uses draft applications. Submission captures a
snapshot and application versions increment on draft edits. Reviewers may assign,
request changes, approve or reject. A changes-requested application must be edited and
resubmitted before approval. Self-approval is denied independently of platform
permission grants.

Approval atomically creates the tenant, initial owner membership, scoped RBAC role
assignment and initial verification case. Rejection requires a reason code. Suspension
hides public visibility, suspends active memberships and revokes scoped RBAC
assignments. Restoration is controlled and reactivates restorable memberships and
assignments only when parent/tenant state permits it.

## RBAC integration

Module 03 remains the only authorization authority. Module 06 contributes scope types:

- `organization`
- `legal_entity`
- `institution`
- `branch`

Scope resolvers are registered in `apps/organizations/apps.py`. The bootstrap registers
Module 06 permissions, scoped role templates, onboarding policies and the module registry
entry. Owner/admin/manager/staff/observer role templates are templates only; users receive
actual scoped assignments through controlled membership workflows. Platform administrator
templates receive Module 06 permissions, but sensitive operations still pass through
Module 03 MFA/recent-authentication policy checks.

## Membership, invitations and ownership

Membership records are business relationships, not authorization bypasses. Services
create, suspend, revoke, reinstate and transfer membership state while maintaining
matching Module 03 scoped assignments. Invitations use expiry timestamps and token
hashes; raw tokens are not stored or audited. In local DEBUG responses a token may be
returned for development convenience, but production behavior relies on the Module 07
notification adapter.

Ownership transfer is a tokenized two-sided workflow. Generic PATCH operations cannot
transfer ownership. Final-owner removal is blocked. Ownership transfer acceptance uses
an active target membership, creates/reassigns owner roles and revokes the prior owner
role in one controlled flow.

## Verification and sensitive data

Organization, institution and legal-entity verification cases are separate records.
Evidence uses controlled references. Legal entity registration numbers and tax references
are encrypted at rest using Module 02 utilities, indexed only by digest and masked unless
the caller has sensitive-data permission. Material legal-entity changes after verification
revert the entity to pending verification and create a new verification case.

File-backed evidence/media is deliberately fail-closed until Module 11 is available.
Non-file controlled evidence references can still be recorded.

## Public profiles and tenant isolation

Public organization/institution endpoints expose only safe public fields and only for
approved active records whose visibility is `public` or `limited`. Verification completion
promotes hidden verified records to `limited` visibility; suspension hides them again.
Private operational/application/audit fields are never emitted by public serializers.

Selectors scope list endpoints to memberships/tenant relationships for ordinary users.
Admin queues are separate endpoints and require explicit review/admin permissions.

## Publisher and creator relationships

`OrganizationPublisherLink` and `OrganizationCreatorAffiliation` reference Module 05
`PublisherProfile` and `CreatorProfile` through adapters. No publisher/creator profile is
duplicated in Module 06. Only approved active/restricted Module 05 profiles are linkable.
Relationship changes are audited and are organization-scoped authorization decisions.

## Audit and observability

`OrganizationAuditEvent` is append-only and stores actor, subject, tenant references,
object type/id, action, previous/new safe states, reason code and correlation ID. Module 01
metadata sanitization is reused. Raw invitation tokens and sensitive legal identifiers are
never written to audit payloads.

Celery maintenance tasks cover invitation expiry, verification expiry, permission-cache
invalidation, hierarchy validation and controlled RBAC backfill.

## External integration state

- Module 07 notification delivery is not installed. The adapter returns a safe no-op
  result (`module07_not_installed`) rather than pretending delivery occurred.
- Module 11 media/evidence storage is not installed. File/media operations fail closed.
- Modules 01–05 integrations used by this module are real and tested.

# Institution management

Institutions are created through approval of `InstitutionApplication` records. An
organization owner/admin/manager or authorized scoped representative can register an
institution only for a tenant where Module 03 grants `organizations.manage_institutions`.

## Approval side effects

Approval atomically:

- creates the institution in active approved state
- creates an institution verification case
- grants the applicant the `institution_owner` membership
- creates the scoped Module 03 institution-owner assignment

## Updates and lifecycle

Institution update services accept only safe editable fields and validate same-tenant
legal entity references. Suspension revokes scoped institution assignments, suspends
active memberships and branches, and hides the public profile. Restoration reinstates
suspended memberships and assignments only when the parent organization is active and
the institution itself remains approved.

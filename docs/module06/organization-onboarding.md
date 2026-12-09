# Organization onboarding and approval

## Flow

1. A verified active user creates a draft `OrganizationApplication`.
2. The applicant may edit only draft/changes-requested applications. Version increments.
3. Submission captures a snapshot and is idempotent while already in a submitted/review state.
4. An administrator/reviewer may assign review, request changes, approve or reject.
5. A changes-requested application must be resubmitted before approval.
6. Approval atomically creates the organization, owner membership, scoped owner RBAC
   assignment and initial organizational verification case.
7. Rejection requires a reason code.

## Controls

- Applicant self-approval is denied before permission evaluation succeeds.
- Protected workflow fields (`status`, decision fields, organization reference) cannot
  be mass-assigned through application creation/update APIs.
- Duplicate active applications are blocked by database constraints.
- Organization updates reject unsupported/protected fields.
- Suspension revokes active scoped RBAC assignments and hides public visibility.
- Restoration recreates assignments only for approved organizations whose memberships
  are restorable.
- Approval, rejection, suspension, restoration and ownership operations retain Module 03
  MFA/recent-authentication enforcement.

## Ownership invariant

At least one active owner must remain. The final owner cannot be revoked. Ownership
changes are performed only by the tokenized transfer workflow, never by generic PATCH.

## Addresses and verification

Organizations, legal entities, institutions and branches accept nested address objects
where their write APIs expose address fields. Addresses are validated and persisted in
the same transaction as the owning object.

Verification cases are available through nested routes such as
`GET/POST /api/v1/organizations/{id}/verification/`,
`GET/POST /api/v1/institutions/{id}/verification/` and
`GET/POST /api/v1/organizations/legal-entities/{id}/verification/`. Evidence submission
uses controlled references. File-backed evidence storage remains blocked until Module 11.

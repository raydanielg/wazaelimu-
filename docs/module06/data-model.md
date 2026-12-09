# Module 06 data model

## Core objects

- `Organization`: approved organization tenant and public/verification/lifecycle state.
- `OrganizationApplication`: versioned onboarding application and immutable submission snapshot.
- `LegalEntity`: legal identity belonging to exactly one organization. Registration
  and tax references are encrypted at rest; deterministic digests support uniqueness.
- `Institution`: educational institution under one organization and optionally one
  same-organization legal entity.
- `InstitutionApplication`: versioned institution registration workflow.
- `Branch`: campus/office/operating location under one institution.
- `Address`: controlled reusable address value object.

## Membership and control

- `OrganizationMembership` / `InstitutionMembership`: business membership state.
- `OrganizationInvitation` / `InstitutionInvitation`: token-hash-only invitation state.
- `OrganizationOwnershipTransfer` / `InstitutionOwnershipTransfer`: explicit tokenized transfer workflow.
- RBAC assignment references are stored for reconciliation but are never themselves authorization.

## Verification and audit

- Verification cases exist separately for organizations, legal entities and institutions.
- Evidence rows reference either controlled evidence references or future Module 11 assets.
- `OrganizationAuditEvent` stores safe before/after business metadata, actor, subject,
  tenant references, correlation ID and reason codes. Raw secrets, tokens and password
  material must never be written to audit payloads.

## Important constraints

- unique live membership per user/organization or user/institution
- valid membership time windows
- one pending ownership transfer per organization/institution
- institution names unique per organization
- branch codes unique per institution
- one active primary branch per institution
- legal registration/tax digest uniqueness per country
- active application uniqueness per applicant/proposed tenant/name

## Deletion posture

This module is audit-heavy and relationship-heavy. Production operation should use
lifecycle states (`suspended`, `inactive`, `revoked`, `closed`) rather than hard
deletion. Hard deletion can break auditability, RBAC reconciliation and evidence
retention obligations.

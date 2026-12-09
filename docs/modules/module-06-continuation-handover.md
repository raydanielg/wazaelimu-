# Module 06 Continuation Handover

The user approved proceeding with MODULE 06 — Organization & Institution Management after completion of Module 05.

Current backend facts:

- Project root: `/Users/group/Desktop/ezra/wazaelimu+`; backend root: `backend/`.
- Use `backend/.venv/bin/python`; PostgreSQL is local port 5433.
- `apps.creators` implements Module 05. Do not duplicate CreatorProfile, PublisherProfile or PublisherMembership.
- Module 03 now supports scope type `publisher` and controlled internal methods `assign_role_as_system` / `revoke_assignment_as_system` in `RoleAssignmentService`.
- Module 03 scope types will need `organization`, `legal_entity`, `institution`, and `branch` added deliberately, with migration and resolvers.
- Final Module 05 verification: full regression 234/234 passed; Module 05 17/17 passed; coverage-enabled regression total 69%; OpenAPI 0 errors.
- Module 05 classification: PARTIALLY COMPLETE because legal/media/KYC/organization/finance/notification/central-audit dependencies remain external.
- Important Module 05 files: `apps/creators/models.py`, `apps/creators/services/creator_service.py`, `apps/creators/services/publisher_service.py`, `apps/creators/bootstrap.py`, `docs/modules/module-05-final-implementation-report.md`.
- Product decisions report: `docs/business/module-05-open-decisions.md`.

Module 06 must implement separate Organization, LegalEntity, Institution and Branch domains; shared Address; applications/verification; organization and institution membership/invitations; scoped RBAC; publisher links and creator affiliations without duplicating Module 05 ownership; strict tenant isolation and audit.

Before coding, inspect actual current files. Do not rely only on this note.

# Module 03 Acceptance Criteria Checklist

Status legend: implemented and locally verified unless explicitly marked partial/deferred.

## A. Permission registry

- [x] Permission model with UUID keys and stable unique codes.
- [x] Controlled idempotent registration service.
- [x] Permission validation and action vocabulary enforcement.
- [x] Activation/deactivation service protection for critical access permissions.
- [x] Module ownership fields.
- [x] Registry verification command.

## B. Role management

- [x] Six foundational system roles.
- [x] Custom role creation/update/activation/deactivation.
- [x] Role-permission mappings.
- [x] Protected system-role controls.
- [x] Role versioning and revision snapshots.
- [x] Clone validation; system-role cloning denied.
- [x] Dangerous combination detection helper.

## C. User assignments

- [x] Multiple roles per user.
- [x] Explicit assignments and duplicate active-assignment constraint.
- [x] Assignment expiry and expiry task.
- [x] Suspension and restoration.
- [x] Revocation with post-commit cache invalidation.
- [x] Approval workflow for privileged/sensitive roles.
- [x] Self-escalation protection.
- [x] Concurrent duplicate-assignment database protection test.

## D. Scoped authorization

- [x] Global scope.
- [x] Self/ownership-aware evaluation.
- [x] Resource/assigned-queue matching primitives.
- [x] Organization/institution/department scope abstractions.
- [x] Missing scope and cross-scope denial.
- [x] Fail-closed behavior when authoritative scope resolvers are absent.
- [~] Organization/institution integration is interface-only because those business modules are outside Module 03.

## E. Authorization engine

- [x] Default deny.
- [x] Permission evaluation and multi-role aggregation.
- [x] Object ownership checks and resolver registration.
- [x] Scope checks.
- [x] Separation-of-duties conflict rules.
- [x] MFA enforcement using Module 02 session state.
- [x] Recent-authentication enforcement using Module 02 session state.
- [x] Diagnostic explain function.
- [x] Fail-closed evaluation exception behavior.

## F. Security

- [x] Privileged role protection.
- [x] Maker-checker protection.
- [x] IDOR/horizontal-access tests.
- [x] Vertical privilege/self-assignment tests.
- [x] Cache invalidation and revocation consistency tests.
- [x] Sensitive denial audit events.
- [x] Concurrent assignment race test.
- [x] Protected/read-only sensitive Django admin surfaces.
- [~] No external penetration test, production-like chaos test or formal load test has been performed.

## G. API

- [x] Role APIs.
- [x] Permission APIs.
- [x] Assignment APIs.
- [x] Approval APIs.
- [x] Scope APIs.
- [x] Current-user access APIs.
- [x] Audit APIs.
- [x] Swagger/OpenAPI/ReDoc integration.
- [x] Pagination and controlled list authorization.

## H. Testing

- [x] Unit tests.
- [x] Integration tests.
- [x] API tests.
- [x] Security tests.
- [x] Concurrency test.
- [x] Migration consistency check (`makemigrations --check`).
- [x] Module 01/02 regression suite.
- [~] Performance evidence is a local engineering smoke test, not production capacity validation.

## I. Delivery

- [x] Architecture documentation.
- [x] Database documentation.
- [x] API documentation.
- [x] Permission catalog and role matrix generated from seeded data.
- [x] Security and scope documentation.
- [x] Operations documentation.
- [x] Developer integration documentation.
- [x] Final readiness report.

## Readiness conclusion

Module 03 is **partially complete**. Core centralized RBAC, privileged assignment workflow, object/scope interfaces, APIs, audit, cache invalidation and regression tests are implemented and locally verified. Production readiness remains blocked by future-module resolver integration, lack of production-like deployment/load validation and absence of an external security review.

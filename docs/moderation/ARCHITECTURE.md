# Moderation Architecture

## Boundary model

Moderation owns cases, assignments, checklist configuration and responses, evidence metadata, decisions, feedback, case history, appeals, rights complaints, takedown cases and moderation events.

Canonical ownership remains:

- Identity: Module 02 users and sessions.
- Authorization: Module 03 permissions/roles/scopes.
- Ownership: Module 05 creator profiles and Module 06 organization/institution records.
- Taxonomy: Module 08 categories, levels, subjects, curriculum data.
- Resources: Module 09 resources, versions, submissions and lifecycle projection.
- Files/security: Module 10 assets, malware scanning, quarantine and processing.

## Intake flow

1. Module 09 creates a locked submission and dispatches `intake_resource_submission_task` after commit.
2. The task is recoverable; failed dispatch does not roll back the authoritative submission.
3. Intake authenticates through the internal API when invoked externally, or trusted in-process task invocation for Module 09.
4. The submission/resource/version references are validated.
5. Active taxonomy, creator owner status, rights declaration and original media readiness are checked.
6. Media infected/quarantined/rejected states produce `validation_failed`; scan/processing pending states produce `validation_pending` and may recover on retry.
7. The active policy and required active checklist are snapshotted onto the case.
8. Duplicate submissions return the existing case rather than creating another active case.

## Decision flow

The decision service locks the case, verifies permission, self-review exclusion, active assignment, state, checklist completion, reason/feedback requirements and absence of an existing final decision. It then creates the immutable decision, creator feedback, history and event records in one transaction. Resource synchronization is deliberately asynchronous and idempotent.

## Takedown flow

Rights complaints are allegations. An authorized administrator may open a takedown case. Temporary restriction calls Module 09 `PublicationService.suspend`; restoration calls `restore_from_moderation`, using the lifecycle state recorded before restriction where possible. Commerce/refund/entitlement consequences are outside Module 11 and are not fabricated.

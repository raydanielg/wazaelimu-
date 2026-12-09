# Review Workflow

## States

Implemented case states include `received`, `validation_pending`, `validation_failed`, `queued`, `assigned`, `in_review`, `changes_requested`, `approved`, `rejected`, `suspended`, `closed` and `reopened` as model-compatible states. The currently exercised primary flow is:

`received → validation_pending|validation_failed|queued → assigned → in_review → approved|changes_requested|rejected`

Validation-pending cases can be safely retried after media scan/processing state changes. Validation-failed cases remain blocked until a controlled revalidation determines that the dependency state has changed.

## Decisions

- `approve`: requires complete checklist/evidence and synchronizes Module 09 to `approved`.
- `request_changes`: requires reason, creator feedback and actionable correction instructions; synchronizes to `changes_requested`.
- `reject`: requires reason and safe creator feedback; synchronizes to `rejected`.

A first final decision prevents additional final decisions for the same case. Corrections require a controlled reopen/appeal process; ordinary reviewers cannot mutate the decision row.

## Publication boundary

Moderation approval does not publish the resource. Module 09 `PublicationService.publish` still requires an approved lifecycle/version and verified media. This preserves the authorized publication gate.

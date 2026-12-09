# Resource Lifecycle

States: `draft`, `ready_for_submission`, `submitted`, `under_review`, `changes_requested`, `approved`, `published`, `suspended`, `archived`, `rejected`.

Controlled transitions:

1. Creation starts as `draft` with version 1.
2. Editable draft metadata can be updated only in draft/ready/changes-requested states.
3. Submission validates ownership, metadata, taxonomy, rights and fail-closed media readiness.
4. Submission locks the version and sets resource projection to `submitted`.
5. Trusted moderation callback may move `submitted -> under_review`.
6. From `under_review`, moderation may project `approved`, `changes_requested` or `rejected`.
7. An approved version can be published only after media readiness is verified again.
8. Published resources are public only with `visibility_status=public`.
9. Suspension and archive immediately remove public visibility.
10. Changes-requested or published resources can receive a new draft revision through `create_revision`; historical versions are preserved.

Clients cannot set lifecycle state directly.

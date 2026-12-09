# Module 05 Creator API

Namespace: `/api/v1/creators/`. All non-public endpoints use Module 02 authentication and Module 03 authorization.

Implemented endpoints include own profile/status/history, application create/read/update/submit/withdraw/resubmit, verification case and evidence submission/deletion, required agreement retrieval/acceptance/history, public safe storefront by slug, submit-for-review alias, administrative application queues and decisions, administrative evidence/case decisions, suspension and restoration.

Important behavior:

- Mass-assignment/protected fields are rejected.
- Applicant self-review and self-approval are denied.
- Agreement acceptance requires explicit `accepted: true`.
- Media-backed evidence fails closed until Module 11 exists.
- Public output is an explicit allowlist and never includes user ID, contact identity, application data, review notes, evidence, payout or legal records.

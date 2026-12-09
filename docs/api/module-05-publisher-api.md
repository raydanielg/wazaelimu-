# Module 05 Publisher API

Namespace: `/api/v1/publishers/`; administration under `/api/v1/admin/publishers/`.

Implemented endpoints include publisher application create/read/update/submit/withdraw/resubmit, own publisher profile/status, verification case/evidence, membership list/invite/accept/revoke/change, ownership-transfer initiation and target acceptance, publisher agreements, safe public publisher profile, administrative queues, reviewer assignment, changes/approval/rejection, evidence/case decisions, suspension and restoration.

Users with multiple publishers select the publisher with `publisher_id`. Membership type is descriptive only; authority is enforced through scoped Module 03 roles. The final owner cannot be revoked or demoted without replacement. Ownership transfer requires explicit target acceptance.

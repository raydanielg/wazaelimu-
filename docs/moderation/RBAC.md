# Moderation RBAC

Registered permissions include queue/case/history/evidence reads, assignment accept/release, review start, checklist read/respond, evidence create, decision approve/request_changes/reject, administrative assignment/escalation/policy/checklist/report operations, appeal permissions and rights/takedown permissions.

Bootstrap assignments:

- `reviewer_moderator`: operational review permissions excluding administrative policy, reporting, assignment administration and takedown/complaint-resolution controls.
- `creator`: `moderation.appeal.submit` and `moderation.appeal.read_own`.
- `administrator` and `super_administrator`: all moderation permissions through the existing role permission registry.

Module 03 remains authoritative. Privileged administrator actions require the MFA/recent-authentication context configured on those roles.

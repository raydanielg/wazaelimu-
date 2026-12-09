# Module 03 Authorization Security

## Threat controls

| Threat | Control |
|---|---|
| Vertical privilege escalation | Privileged grants require `access.privileged_roles.assign`, approval and MFA/recent session context. |
| Self-escalation | Privileged assignment to the actor is explicitly denied. |
| Custom-role privilege cloning | System roles cannot be cloned; custom roles cannot receive the protected privileged-role grant permission. |
| Horizontal object access | `can_access_object` verifies ownership/scope server-side; ownership-centric permissions do not apply to other users' objects. |
| IDOR | UUID knowledge alone is never authorization. Object and scope resolution occur server-side. |
| Expired/revoked access | Evaluation accepts only active, approved, unexpired assignments for active roles/users. |
| Stale cache privilege | Versioned cache keys are invalidated on commit after role/permission/assignment mutation. |
| Maker-checker bypass | Requester cannot approve own request; approver permission is required; expired requests fail. |
| Role spoofing | Client-supplied role names are never trusted; actor authorization is evaluated from database assignments. |
| Permission spoofing | Client permission claims are ignored; server resolves stable permission codes. |
| Cache failure | Redis misses fall back to PostgreSQL. Evaluation exceptions fail closed. |
| Unauthorized audit access | Audit APIs require sensitive audit permissions and admin audit entries are read-only. |

## MFA and recent authentication

A permission can require MFA/recent authentication. A role can also require them. Evaluation combines both requirements. The authoritative source is the Module 02 `AuthSession` attached to the request:

- MFA requires `auth_session.mfa_verified_at`.
- Recent authentication currently requires session creation within 30 minutes.

Direct service calls without a request/session context cannot satisfy these requirements.

## Separation of duties

Implemented explicit conflict rules include:

- Finance officers cannot use content approval/rejection/publishing permissions.
- Reviewer moderators cannot use financial reconciliation/refund/payout approval permissions.
- Creators cannot approve, reject or publish their own content through object authorization.

Multiple roles aggregate permissions only when assignments are active, approved, unexpired and not prohibited by these rules.

## Audit

Sensitive denied authorization decisions and privileged lifecycle operations are written to `AuthorizationAuditEvent` with sanitized metadata and correlation IDs. Passwords, tokens and secrets must never be written to `safe_metadata`.

## Known limitations

- Scope existence depends on future authoritative module resolvers. Non-global/non-self assignments fail closed until a resolver is registered.
- There is no production load or chaos test yet.
- Automatic notification of approvers is deferred to the future notification module.

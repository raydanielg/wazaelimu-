# Module 03 Role Grant Policy

## Privileged roles

The foundational privileged roles are:

- `administrator`
- `super_administrator`
- `finance_officer`
- `reviewer_moderator`

## Required controls

1. The actor must be authenticated, active and authorized server-side.
2. Privileged role grants require `access.privileged_roles.assign`.
3. Only the seeded `super_administrator` system role receives that permission by default.
4. Custom roles cannot receive `access.privileged_roles.assign`.
5. Privileged self-assignment is denied even for a super administrator.
6. Privileged assignments start as `pending` and require independent approval.
7. The requester cannot approve their own request.
8. Expired approval requests cannot be approved.
9. Inactive/suspended target users cannot receive roles.
10. All decisions are audited and invalidate the target user's permission cache after commit.

## Configurable approval policy

`AuthorizationPolicy` key `rbac.assignment_approval` supports:

```json
{
  "all_privileged": true,
  "role_codes": ["custom_sensitive_role"]
}
```

If absent, every privileged role requires approval. This policy cannot weaken the restriction that only the protected privileged-grant permission can assign privileged roles.

## Break-glass initial provisioning

`bootstrap_rbac` never elevates existing accounts. If no super administrator exists, the controlled one-time command is:

```bash
WAZA_RBAC_BREAKGLASS_CONFIRM=PROVISION_FIRST_SUPERADMIN \
python manage.py provision_superadmin --email person@example.com --reason "ticket/reference"
```

The command refuses to run if an active super administrator already exists, requires an active user, writes an emergency audit event and must be approved out-of-band by platform ownership. It is not a normal API operation.

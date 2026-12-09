# Module 05 Publisher Membership Security

Membership type is not authorization. Actual permissions come only from Module 03 scoped role assignments under the `publisher` scope.

Controls implemented:

- No self-invitation or self-promotion.
- Invitations expire and require invitee acceptance.
- Membership acceptance activates scoped RBAC through Module 03's controlled system service.
- Revocation and type changes revoke stale scoped assignments and atomically create replacements.
- Last active owner cannot be revoked/demoted.
- Publisher suspension suspends memberships and revokes scoped assignments; restoration reactivates controlled assignments.
- Ownership transfer is two-step: authorized owner initiates and target member explicitly accepts within the bounded window.
- Scoped authorization is evaluated server-side for every protected membership operation.

# Membership, invitations, ownership and RBAC

## Business membership versus authorization

Membership is a business relationship and audit anchor. Authorization always uses
Module 03. When membership becomes active, a scoped role assignment is created.
When suspended/revoked/expired, the referenced assignment is revoked. Losing a
membership row never automatically grants access, and deleting an assignment does not
mutate business membership state.

## Invitations

Invitation tokens are random, stored only as hashes, expire according to policy and
can be accepted or declined only by the invited user/verified destination. Owner or
institution-owner access cannot be granted through ordinary invitations.

## Ownership transfer

Only an active owner can initiate transfer to another active member. The workflow
uses a hashed token, expiry, row locking and one-pending-transfer constraint. On
acceptance, old owners become administrators, the target becomes owner and all scoped
RBAC assignments are reconciled in the same transaction. Generic update endpoints do
not change ownership.

## Administrative membership operations

Scoped managers can suspend, reinstate, revoke or change non-owner membership types.
Self-revocation through privileged member management is denied; account-level
resignation should be implemented as a separate user intent workflow.

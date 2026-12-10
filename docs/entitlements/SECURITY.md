# Security and Ownership

- Never accept frontend payment state, user ownership, access grants, permission lists, or entitlement status as authority.
- Captures are loaded by event ID from Module 13's `PaymentEventOutbox` and cross-checked with the captured attempt plus Module 12 paid order/payment reference.
- Internal HTTP routes require caller-specific service tokens. Event APIs accept only event IDs and resolve authoritative records internally.
- My Library queries are always scoped to the authenticated owner. Unknown and cross-owner identifiers return 404.
- Entitlement access is checked against current Resource/ResourceVersion and Moderation takedown state. Module 10 rechecks on token issue and token redemption; delivery tokens remain short-lived.
- Entitlement and history records use UUIDs, unique source item/scope constraints, idempotent inbox records, database transactions, and Core audit events for lifecycle actions.
- Media asset storage paths and payment provider credentials are not exposed.

## Remaining review

Service tokens require production rotation and transport security review. The internal in-process media adapter and database outbox consumer have not received an independent security review. Institution membership validation, seat/domain licensing, Reader/Player sessions, and provider-to-entitlement external webhook delivery are not implemented. Do not enable paid access in production until security and operational reviews are complete.

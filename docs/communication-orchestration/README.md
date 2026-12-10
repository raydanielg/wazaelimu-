# Module 18 — Communication Orchestration

Module 18 owns approved event-to-workflow orchestration and durable communication intent records. Module 07 remains the only delivery/template/provider owner; Module 04 remains the preference owner. No email/SMS/push provider or notification message model is added here.

## Current event scope

The initial trusted source adapter reads persisted `PaymentEventOutbox` records for `payment.captured`, `payment.failed`, and `refund.completed`. It resolves the customer from the authoritative PaymentAttempt/Refund and Commerce Order records; callers cannot provide a recipient ID or event payload. Other owning modules have independent outboxes but do not yet have Module 18 adapters.

Admin-created workflows start as drafts. `seed_communication_workflows` creates disabled payment templates where Module 07 has a published template. Enabling a workflow requires an active Module 07 event definition and published template. Marketing and engagement categories are blocked pending approved consent policy.

## Module 07 handoff

`COMMUNICATION_ORCHESTRATION_MODULE07_HANDOFF_ENABLED` defaults to `False`. While disabled, intent processing records `blocked / MODULE_07_NOT_READY`; intents are preserved for an authorized retry after readiness review. When deliberately enabled, the in-process `NotificationService.dispatch()` contract is used and the result is recorded as accepted/suppressed/failed. Acceptance is not delivery; Module 18 does not mirror delivery status. The existing HTTP `notifications/internal/events` endpoint is not used because it relies on a shared token and caller-provided recipient.

Provider selection defaults to console in Module 07 and its FCM adapter is unconfigured. Do not enable the handoff for production based only on the Module 18 feature switch.

## Internal event contract

`POST /api/v1/internal/communication/events/` accepts only `source_module`, `source_event_id`, and `event_type`. Today only `payments` is accepted. The caller signs `unix_timestamp + "." + raw_request_body` with the source-specific secret configured in `COMMUNICATION_EVENT_SOURCE_SECRETS`; send `X-Communication-Timestamp` and `X-Communication-Signature: sha256=<hex>`. The event must already exist in the Payments outbox. A five-minute timestamp window and unique `(source_module, source_event_id)` inbox constraint prevent replay/duplication; conflicting persisted payload changes are quarantined.

Celery polls the Payments outbox and pending intents. The source outbox is read-only. Module 18's `WorkflowEventInbox` is a consumer receipt ledger, not a global event bus. Events seen before an approved workflow is enabled are not retroactively delivered.

## Operations and policy

- `python manage.py seed_communication_workflows` creates disabled draft workflows where the Module 07 template contract exists.
- `python manage.py reconcile_communication_intents` reports pending/blocked/retryable intent counts; add `--apply` to hand off pending intents.
- `python manage.py inspect_workflow_exceptions --limit 100` lists failed/conflicting inbox receipts without mutation.
- Admin workflow mutations require Module 03 permissions, MFA/recent authentication, and a reason; audit snapshots are versioned.

No payout/finance, creator/resource approval, identity lifecycle, entitlement, learning reminder, or marketing source adapter is active. No quiet-hour or guardian-consent policy is added. See `INITIAL_REPOSITORY_AUDIT.md` and `DELIVERY_STATUS.md`.

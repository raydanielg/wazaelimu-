# Audit and History

Case history records intake, validation refresh, assignment, review start, checklist responses, decisions, appeals and related events. Records include actor, action, previous/new state where applicable, reason code, metadata, timestamp and correlation ID.

`ModerationEvent` is a domain-event record only. It is not a notification outbox and does not prove Module 07 delivery. Module 09 performs its own resource-side audit/event writes when lifecycle projections are applied.

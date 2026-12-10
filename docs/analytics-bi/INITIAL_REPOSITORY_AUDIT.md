# Module 20 Repository Audit

## Architecture and shared infrastructure

- This is a Django/DRF modular monolith backed by PostgreSQL. Redis is the shared cache/Celery broker-result backend; Celery Beat already runs maintenance and module-specific workers. No external data warehouse, generic analytics store, BI dashboards, report-run service, export storage, or Module 20 app exists.
- Module 01 owns persisted settings/feature flags and configuration auditing. Module 02 owns `identity.User`; Module 03 owns RBAC and authorization audit records; Module 04 owns privacy/profile data. Module 20 must not copy those records or define age/guardian controls.
- Existing health/readiness endpoints are point-in-time dependency checks, not historical uptime monitoring. There is no persisted SLI/SLO source for Platform Availability.
- Existing report-like endpoints are operational/module-specific. CSV taxonomy/resource metadata exports are not a general report engine. Notification analytics only describes delivery and is not marketplace analytics.

## Authoritative event and record inventory

| Source | Real persisted source | What can safely be measured | Important limitation |
|---|---|---|---|
| Module 09 resources | `ResourceEvent`, `Resource`, `ResourceVersion`, `ResourceSubmission` | Publication lifecycle and catalogue counts | No detail-view/impression event |
| Module 11 moderation | `ModerationCase`, immutable `ModerationDecision` timestamps | Submission-to-decision elapsed time for completed cases | Intake completeness and reopened-case policy need confirmation |
| Module 12 commerce | Immutable `PaymentStatusEvent` evidence (`outcome`, type, amount/currency, time) and append-only `OrderItem` snapshots | Processed capture/order-item counts; currency-scoped transaction event counts | Not a Finance ledger; order totals are not authoritative recognized revenue |
| Module 13 payments | `PaymentAttempt`, `Refund`, `PaymentEventOutbox`, provider reconciliation/settlement references | Attempt status and verified payment/refund event counts | Provider outbox payloads can be sensitive; payout references do not supply Finance balances or payout SLA policy |
| Module 14 entitlements | `EntitlementOutboxEvent`, `EntitlementEventInbox` | Entitlement grant/lifecycle counts if a metric is approved | Access grants do not prove consumption |
| Module 15 reader/player | `ConsumptionOutboxEvent`, `ProgressEvent`, `LearningProgress` | Authenticated reader-session starts, ebook progress, current completion state | `resource.download_authorized` is authorization, not a completed download; current player outbox emits unavailable events, not qualified playback/completion |
| Module 16 sharing | `SharingOutboxEvent`, configuration/security events | Embed session/configuration activity | No public share-click/copy-link event exists; configuration events are not shares |
| Module 17 ratings | `RatingEvent`, `RatingOutboxEvent`, `RatingSummary` | Valid rating summary and count; outbox event history | Use Module 17's qualifying aggregate; do not count reviews or expose authors |
| Module 05 creators | `CreatorOnboardingEvent`, `CreatorProfile`, user profile timestamps | Limited creator activation projection | No single authoritative "creator activation" timestamp/event; publisher scope differs |
| Module 19 discovery | PostgreSQL search projection and APIs | Search listing is available | No search submission/result-click analytics provider is wired; Module 19's trending endpoint is currently an unavailable placeholder |
| Platform operations | Celery state/logging and readiness endpoint | Current task/provider state where persisted | No durable historical uptime source or generic job observability projection |

Other persistent event/inbox patterns include `CommerceOutboxEvent`, `PaymentEventOutbox`, `EntitlementEventInbox`/`EntitlementOutboxEvent`, `ConsumptionOutboxEvent`, `SharingOutboxEvent`, `RatingEvent`/`RatingOutboxEvent`, Module 09 `ResourceEvent`, and Module 18 `WorkflowEventInbox`. There is no global event bus. Module 20 should poll only narrowly approved source records, never claim ownership of source delivery status, and keep its own idempotent inbox.

## Actual event schemas and safe use

- Commerce's normalized `PaymentStatusEvent` is the best cross-module capture evidence: `source_event_id` is unique, `outcome="processed"` distinguishes accepted transitions, and it stores order, amount, currency and occurrence time. `OrderStatusService` accepts `payment.captured`, failed, pending, expired, disputed and refund events, validating amount/currency/order state before recording. Analytics may count processed captures but must not turn amounts into revenue or include customer identity.
- Payment outbox status events are durable but include more provider/payment context than analytics needs; prefer the normalized Commerce evidence for order-item purchase counts. The Payments `PaymentAttempt`/`Refund` models remain authoritative for payment execution state; Finance integration is absent.
- Reader events include `reader.session_started`, `ebook.progress_updated`, `reader.session_closed`, `resource.download_authorized`, and `player.session_unavailable`. Only session-start/progress are candidates for qualified reading activity. No video start/progress/completion or confirmed file-download event currently exists.
- Sharing events observed are embed/configuration/security operations; they cannot be labeled social/resource shares. Ratings use Module 17's valid `RatingSummary`; the event outbox contains review metadata and must not be copied wholesale.
- No browser/client event endpoint is a trusted source of purchases, completions or views. Module 19's search API does not yet write analytics events.

## Source-of-truth gaps and BI implications

- No Finance app, double-entry ledger, commission/balance read model, payout SLA policy, or Finance reporting adapter is implemented. `Commerce`'s Finance adapter explicitly returns an unresolved commission policy. Payment `PayoutExecutionReference` is an execution reference, not an accounting ledger. Module 20 will expose no financial totals, creator balances, commissions, refunds-as-revenue, or payout SLA until Finance supplies an authorized read contract.
- Qualified detail views, impressions, search funnel events, verified downloads, successful player playback/completion, share clicks and validated system uptime have no source. Corresponding rankings/KPIs must return unavailable, not zero or fabricated data.
- Supported trend inputs currently possible are processed purchases, authenticated reader session/progress counts, rating summaries and possibly Module 15 completion snapshots. We will use separately labeled metric rankings, not the SRS's illustrative blended weights. Weight calibration, cohort minimums and any public threshold require product approval; no default threshold will be invented.
- No report definition/export mechanism exists. Initial reporting can provide fixed, RBAC-protected JSON projections only; arbitrary SQL and private financial exports are excluded.
- Privacy risks include minors' activity, source event payloads containing user/order/session references, creator competition data, and low-volume institution cohorts. Module 20 will store only resource/creator/category references and minimized event facts; it will not store user, session, IP, provider secrets or full source payloads in its analytics fact table.

## Database, security, reliability and performance concerns

- Add a rebuildable, time-indexed normalized event fact plus unique source receipt, daily resource aggregates, versioned trending policy/snapshots and data-quality audit records. Do not modify source outboxes or authoritative business rows.
- Poll source outboxes with bounded batches and `select_for_update(skip_locked=True)` where safe. Store source module/event identifiers and payload digest; exact duplicate is a no-op, changed payload becomes an auditable conflict. Late events trigger deterministic day-bucket rebuilds.
- All timestamps remain UTC; reporting day/week boundaries use `settings.TIME_ZONE` and Monday week starts. Currency remains explicit. No cross-currency sums/conversions are allowed.
- Admin, finance and creator dashboard queries need separate permissions and object scope. Market/creator insights require suppression thresholds before release; because none are approved, low-volume market-segment outputs will be withheld.
- Current dataset size and production workload are not available. No performance results can be claimed until a representative dataset and load profile are provided. Avoid PostgreSQL partitioning or a warehouse before measuring actual scale.

## Implementation sequence

1. Build a read-only source-event consumer for processed payment captures and Module 15 reader/progress records, with strict schema, dedupe, minimized facts and a data-quality ledger.
2. Aggregate deterministic local-time daily resource metrics; keep unsupported measures explicit.
3. Add versioned per-metric/per-period trend policy and immutable snapshot batches; default policy is disabled until approved thresholds are set.
4. Expose authorized trend/dashboard projections; connect Module 19 through a narrow provider contract.
5. Implement only KPIs backed by real timestamps/statuses and fixed operational/content JSON reports; report missing Finance/observability metrics as unavailable.
6. Add reconciliation, dry-run rebuild commands, privacy/permission tests, API schema checks and honest benchmark/readiness documentation.

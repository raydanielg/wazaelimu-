# Module 19 Repository Audit

## Reusable components

- The modular monolith uses Django/DRF and PostgreSQL (`DATABASE_URL`); Redis backs Django cache and Celery is configured. No Elasticsearch/OpenSearch service or PostgreSQL search app/configuration is currently registered.
- Module 01 configuration is environment/settings-driven; no discovery-specific persistent feature-flag registry was found. Module 02's `identity.User` remains the account identity and Module 03 provides `AuthorizationService`/permission catalogs. Discovery adds only admin index read/rebuild permissions.
- Module 06 owns organizations/institutions and memberships, but Module 09's public catalogue contract does not expose an institution-scoped discovery policy. Module 19 therefore returns only `public` resources and does not attempt institution-scoped discovery.
- Module 09 owns `Resource`, `ResourceVersion`, resource lifecycle, public/private visibility, resource type, price metadata, tags/grade assignments by UUID, and durable `ResourceEvent` records. The existing public catalogue already supports basic `icontains` title/description search, taxonomy ID filters, price-mode filtering, tag filtering, and a small fixed order allowlist. It has no relevance ranking, suggestions, facets, result explanations, or personalized discovery feed.
- Public eligibility is represented by `lifecycle_status="published"` and `visibility_status="public"`; Module 09's publication service also checks required media readiness. Search must still filter these authoritative fields at read time to avoid stale index leakage.
- Module 08 owns categories, tags, education levels, grades, curriculum versions and subjects. Module 09 stores many taxonomy relations as UUIDs rather than ORM foreign keys; adapters must resolve active labels from Module 08 and must not create parallel taxonomy rows.
- Module 10 owns `MediaAsset` and renditions. Module 09 keeps media asset IDs; private storage keys are not suitable search output.
- Module 05 has public creator/publisher labels and profile visibility. Module 16's `ShareResourceIntegration` provides a public metadata/availability boundary and canonical URL logic. Discovery can reference public-safe metadata but cannot expose storage or private creator data.
- Module 17 owns `RatingSummary` and the aggregation service. It provides average and eligible count; no Module 19 rating aggregate should be added.
- Module 04 already has `CustomerProfile.learning_interest_references`, `preferred_resource_formats`, `education_level_reference`, `preferred_learning_language`, and `allow_personalized_recommendations` (default false), plus `UserPreference.discovery_preferences`. Reuse these; no second preference table.
- Module 14 owns library/entitlement access. Module 15 already exposes `ContinueLearningView`; Module 19 should call that existing API/service contract rather than recompute progress.
- Module 11 publishes moderation events; Module 09 projects moderation states to resource lifecycle/visibility and records resource events for publish/suspend/archive/restore. Read current visibility at query time regardless of index state.

## Gaps, risks and boundaries

- No existing trending/popularity ranking service, search history, home-page section registry, resource search document, recommendation engine, or discovery analytics service was found. Notification delivery analytics is unrelated.
- Modules 12/13 own orders and payments; purchase-derived popularity cannot be calculated or inferred from those transactional records by Module 19. A qualified analytics/trending contract is required.
- Source modules use independent event models; there is no shared event bus. `ResourceEvent` is the closest resource lifecycle feed. Module 19 uses a consumer receipt/idempotency ledger and does not alter authoritative Module 09 records.
- PostgreSQL built-in full-text search is suitable for the initial provider. Use `simple` configuration and explicitly avoid claiming English/Swahili stemming. No `pg_trgm` extension is configured; the initial design does not depend on it.
- Search must always re-check current resource status/visibility and current published version; a stale projection must not make restricted content discoverable. Listing is not an entitlement grant.
- Avoid cache sharing across personalized users. Personalization is opt-in through Module 04, and initially uses selected subject/format/level preferences only; no private reading history or inferred sensitive attributes are used.
- `popular` and `trending` cannot be truthfully computed without an authoritative qualified analytics provider; return an empty/unavailable section rather than fabricate ranking. Creator/student interactions and purchases must not be exposed.
- Migration risk is limited to Module 19 projection/index tables and a PostgreSQL GIN index. The projection is rebuildable and does not modify Module 08/09 source tables.
- Performance targets (p95 500 ms common catalogue reads; p95 1.5 s search) are targets only. No representative production-scale dataset is available in the repository, so no target is claimed as met.

## Initial implementation sequence

1. PostgreSQL weighted full-text projection, safe query normalization, live eligibility filtering, allowlisted filters/sorts and stable pagination.
2. Idempotent projection sync from Module 09 resource events plus dry-run rebuild/reconciliation.
3. Bounded suggestions, related-resource ranking, opted-in taxonomy-based recommendations and a cold-start new-release section.
4. Reuse Module 17 rating summaries, Module 04 preferences, Module 16 public metadata and Module 15 Continue Learning only through existing owners.
5. Add tests for publication/moderation leakage, input validation, ranking/pagination, privacy, projection replay and migrations; document missing trending/analytics integration.

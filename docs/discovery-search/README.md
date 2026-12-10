# Module 19 — Discovery and Search

Module 19 provides PostgreSQL full-text search over a rebuildable `ResourceSearchDocument` projection. Module 09 remains the resource owner; Module 08 remains taxonomy owner; Module 14/15 retain entitlement and learning progress; Module 17 retains rating summaries; Module 04 retains discovery preferences.

## Search and discovery APIs

- `GET /api/v1/discovery/search/` supports bounded `q`, validated taxonomy/type IDs, language, creator, free/paid, currency-scoped price ranges, minimum rating, allowlisted sort and stable page ordering.
- `GET /api/v1/discovery/search/suggestions/` returns bounded published-title prefix matches only; it does not use other users' searches.
- `GET /api/v1/discovery/search/facets/` returns counts from currently eligible documents.
- `GET /api/v1/discovery/resources/{resource_id}/related/` ranks public resources by matching subject, category, level and type.
- `GET /api/v1/discovery/recommendations/` uses selected CustomerProfile preferences only when personalization is explicitly enabled; otherwise it returns recent releases as cold-start results.
- `GET /api/v1/discovery/home/` includes new releases, opt-in recommendations and Module 15 Continue Learning only when the caller has the existing own-progress permission.
- `GET /api/v1/discovery/trending/` and `/popular/` return safe unavailable/empty responses. No authoritative Trending provider exists in the audited repository.
- `GET/PATCH /api/v1/me/discovery/preferences/` delegates to Module 04's `CustomerProfileService`; education-level reference remains read-only because Module 04 does not expose its update contract.

## Search model

The PostgreSQL provider uses the built-in `simple` text-search configuration and a weighted `tsvector` GIN index: title A; subject/category/tag/creator/curriculum/education-level/type B; short description C; description D. Exact title ties receive a boost, and all sorts use deterministic resource-ID tie-breaks. `simple` performs no claimed English or Swahili stemming.

Queries are Unicode NFKC normalized, whitespace-collapsed, 2–120 characters when nonempty, and passed through Django's PostgreSQL `websearch` parser. Empty queries are safe browse queries. Price ranges require a configured supported currency; cross-currency comparisons are not performed.

The index stores only a projection of the current published version. Search reads also filter current resource lifecycle, visibility, current published-version identity/status, and active takedown restrictions. Resource access remains governed by Modules 14 and 15; search visibility grants no access.

## Index operations

- Resource publication/suspension/archive/restore events are polled from Module 09's `ResourceEvent`; Module 19 stores a consumer receipt and never changes Module 09 event/resource state.
- `python manage.py rebuild_resource_search_index` is dry-run by default; add `--apply` to rebuild.
- `python manage.py reconcile_resource_search_index` is dry-run by default; add `--apply` to index missing documents and remove stale projection rows (never source resources).
- Taxonomy/creator metadata changes without a resource event require the documented projection rebuild/reconciliation path.

No search history or raw query analytics are persisted. Search analytics, personalization from learning history, editorial placement, popular/trending rankings, paid ranking and sponsored content are not implemented.

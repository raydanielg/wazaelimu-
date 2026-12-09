# Open Product Decisions and Current Assumptions

Unanswered decisions remain product-owner decisions: launch resource types, series purchase semantics, currencies and price bounds, preview/cover requirements per type, approved rights options, institutional publishing, contributor attribution policy, update moderation policy, media replacement policy, preview modes and accepted content languages.

Current implementation assumptions:

1. Baseline resource types are configurable rows, not hardcoded business logic.
2. Creator and publisher ownership are supported; institution ownership is rejected.
3. `TZS` is the default supported currency unless deployment configuration overrides `RESOURCE_SUPPORTED_CURRENCIES`.
4. All resource types require original content media before submission.
5. PostgreSQL querying is the initial catalogue search implementation.
6. Series is content structure only, not a commercial bundle or entitlement grant.
7. Media absence is a hard launch blocker for real submissions because validation is intentionally fail-closed.

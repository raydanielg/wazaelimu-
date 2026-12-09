# Operations

- `bootstrap_resource_types`: idempotently registers Module 09 permissions, role grants and baseline resource types.
- `verify_resources`: checks permission registration, migration-visible state and published resources lacking published versions.
- `reconcile_resources`: report-only consistency checks for invalid published/draft/archive state.
- `rebuild_resource_search`: reports eligible published resources for the PostgreSQL runtime-query search backend; supports `--dry-run`.
- `export_resource_metadata`: metadata export boundary; use only under authorized operations processes.

PostgreSQL remains source of truth. There is no separate search index store yet. Event delivery is durable in `ResourceEvent` but external dispatch/consumers remain integration work.

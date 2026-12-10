# Operations

Commands: `bootstrap_payments`, `verify_payments`, `verify_provider_configuration`, and `reconcile_payments` (dry-run by default). Celery schedules bounded webhook retry, event dispatch, and aged-ambiguity exception detection. Review `WebhookEvent` dead letters and open reconciliation exceptions through authorized database/operations tooling; no administrative dashboard or alert routing exists.

Provider outage/timeout means unresolved, not failed. Do not ask customers to pay again or issue manual status edits.

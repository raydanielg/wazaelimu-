# Architecture

Commerce order validation occurs before an attempt is recorded. The attempt and status history commit before the provider network call; provider timeouts remain ambiguous and set reconciliation-required. Adapter selection is an explicit in-process allow-list keyed by stable adapter code, never a database import path. Provider-specific signature, timestamp, merchant, and payload rules belong to a verified concrete adapter.

Verified webhooks persist a safe canonical event before an asynchronous task processes it. Payment state changes append status history and create a durable event outbox record. A consumer projects only trusted canonical events to Commerce. No Finance or Entitlements service is installed.

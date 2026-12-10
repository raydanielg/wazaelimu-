# Status Inquiry

The customer refresh endpoint is throttled and scopes attempts to the authenticated user's own order. An unresolved/timeout result leaves the attempt pending and flags reconciliation; it never instructs a second payment. A concrete adapter must normalize status, amount, currency, merchant and provider timestamp before the service can apply a transition. Provider inquiry scheduling and production rate limits remain unverified.

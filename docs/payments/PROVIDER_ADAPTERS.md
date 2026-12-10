# Provider Adapters

`BaseProviderAdapter` defines payment, webhook, inquiry, refund, payout, settlement, configuration, and health operations. Capability declarations default false and require explicit supported currencies/methods. The registry accepts only explicitly registered adapter objects; no production or sandbox adapter is registered in this repository.

Do not implement signature logic from this generic interface alone. Obtain the selected provider's official signing, request, status, refund and idempotency documentation first. Adapter errors must distinguish definitive failure from ambiguous timeout.

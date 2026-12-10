# Finance Integration

Finance is absent from this repository. `FinanceAdapter` intentionally reports the commission policy as `unresolved`; no percentage, fee, creator payable, wallet, ledger account, journal entry, or payout is invented.

The order item snapshot preserves gross line value, discount allocation field, currency, owner/creator references, and policy reference/snapshot fields. `commerce.order.paid` includes order/item/payment references and captured amount for a future Finance consumer. Commerce does not post or mutate Finance ledger entries. A durable outbox exists, but no Finance delivery/acknowledgement worker is installed.

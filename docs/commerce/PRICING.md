# Pricing

The quote engine reads the published Module 09 price, validates `paid` mode, positive amount, and configured currency, and uses `Decimal` arithmetic (never binary floating point). Current Resource storage and Commerce order amounts use two fractional digits; broader currency exponent support requires an approved currency configuration and schema policy.

No tax, service fee, payment fee, or commission is added. Discounts are zero until an approved promotion path is implemented. Finance's pricing adapter returns `status: unresolved` with no policy reference or rate; Commerce does not calculate commission. Quotes expire after the configured `COMMERCE_QUOTE_TTL_SECONDS` (default 600 seconds). Confirmed orders retain quote and resource snapshots.

# Module 13 — Payments

## Status

Payments foundation is installed but **NOT READY**. No provider has been selected or onboarded, and the adapter registry ships empty. Therefore payment-method discovery returns no methods and payment initiation/webhook processing cannot be enabled in a normal deployment.

## Ownership

Payments owns provider/account references, payment attempts, provider transactions, webhook receipts, status history, refund/dispute records, payout execution references, reconciliation exceptions, and the Payments event outbox. Commerce owns orders; Finance owns approvals and ledger effects; Entitlements owns access grants.

## Setup

```sh
python manage.py migrate
python manage.py bootstrap_core
python manage.py bootstrap_commerce
python manage.py bootstrap_payments
python manage.py verify_payments
python manage.py verify_provider_configuration
```

No credentials or production providers are created by bootstrap. Configure only after provider procurement and approved adapter implementation. Secret references resolve environment variable names; secret values are never stored in models.

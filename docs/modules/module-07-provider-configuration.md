# Provider configuration and certification

Settings shape:

```python
NOTIFICATION_PROVIDERS = {
    "email": "smtp",          # or console
    "sms": "sms-webhook",     # or console
    "push": "fcm",            # or console
}
NOTIFICATION_INTERNAL_SERVICE_TOKEN = "..."
NOTIFICATION_WEBHOOK_SECRETS = {"smtp-webhook": "...", "sms-webhook": "..."}
NOTIFICATION_SMS_WEBHOOK_URL = "https://..."
NOTIFICATION_SMS_API_TOKEN = "..."
NOTIFICATION_SMS_SENDER = "Waza"
```

## Email

SMTP uses Django email settings and `DEFAULT_FROM_EMAIL`. Configure TLS/authentication through the deployment environment. SMTP acceptance is not a delivery receipt unless the provider bridge emits signed callbacks.

## SMS

A generic HTTPS webhook bridge is implemented. The bridge owns provider-specific credentials. Module 07 posts destination, text, sender and idempotency key over HTTPS with an optional bearer token. A deployment-specific bridge must be certified against the selected SMS provider sandbox before production use.

## Push

The push boundary and device registry are implemented. The current FCM class is an explicit unconfigured fail-fast adapter, not a production-certified sender. Production push requires completing OAuth/service-account integration and certifying token invalidation, payload limits and error mapping.

## Certification checklist

Before production enablement, run provider sandbox tests for accepted delivery, invalid destination, timeout, replayed callback, invalid callback signature, rate limiting, redacted errors and provider reference reconciliation. Record results in the final readiness report.

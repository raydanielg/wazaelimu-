# Channels, locale and quiet hours

## Channel eligibility

The engine selects channels from the event definition, then removes channels disallowed by the category, disabled by user preference, blocked by suppression, lacking a verified destination, or lacking an active push device. Mandatory categories retain in-app fallback when possible. Marketing is suppressed until consent is implemented.

## Channel behavior

- `in_app`: durable inbox message, immediately marked delivered when processed.
- `email`: SMTP provider when configured, otherwise console provider in development/test.
- `sms`: generic HTTPS webhook provider when configured, otherwise console provider in development/test.
- `push`: device-token based provider boundary. FCM production sending is not certified in this implementation.

## Locale

Module 04 preferred language is resolved first. Unsupported or missing locales fall back to English. Template lookup falls back from exact locale/channel to English/channel and then any published version. Missing templates produce safe plain fallback text; production deployment should treat missing template coverage as an operational incident.

## Quiet hours

The preference adapter boundary includes `get_quiet_hours`, but Module 04 currently has no durable quiet-hours model. Therefore quiet-hours deferral is an explicit interface placeholder, not silently faked. When Module 04 adds quiet hours, delivery selection must defer non-critical notifications while allowing critical security and identity delivery.

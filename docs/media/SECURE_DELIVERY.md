# Secure Media Delivery

## Private-by-default rule

Original files are private. Knowing or guessing an asset ID, filename or object location must not expose content. Asset APIs never return private object keys, bucket names or permanent storage URLs.

## Token delivery

The current implementation uses application-signed tokens rather than public object URLs. Tokens are scoped to:

- media asset ID
- storage object ID
- object/rendition role
- issuing user ID

Tokens expire after `MEDIA_DELIVERY_TOKEN_SECONDS` (default 300 seconds). Resolution rechecks token validity, current asset lifecycle and scan state. Cross-user token use is denied when an authenticated user is present. Full tokens must not be written to ordinary logs.

## Protected originals

Upload ownership is intentionally insufficient for original-file delivery. Future Entitlements/Reader/Player services must make purchase/borrowing/access decisions and call a trusted delivery contract. Module 10 does not implement payment or entitlement logic.

Currently, original delivery requires explicit `media.assets.protected_delivery` authorization and is intended for controlled operational access only. Without that authority or a future trusted entitlement integration, original delivery fails closed.

## Renditions and previews

Preview renditions are separate generated objects. Failed or unready renditions are not served. Current preview issuance is conservative and owner/admin oriented; platform-wide public marketplace preview policy is not finalized.

Quarantined, unscanned, processing-failed, archived or otherwise non-ready assets are denied.

## CDN and signed object URLs

CDN delivery, signed cookies and provider-native signed URLs are not configured. The S3 adapter can generate presigned URLs, but production delivery has not been certified. The current application token path avoids exposing storage keys but proxies bytes through Django and is not a high-scale CDN architecture.

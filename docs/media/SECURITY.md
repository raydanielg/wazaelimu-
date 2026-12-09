# Media Security

## Threat model and current mitigations

| Threat | Current mitigation | Remaining gap |
|---|---|---|
| Malware upload | scan state machine, EICAR development scanner, quarantine | no production scanner |
| Scanner outage | fail-closed unavailable/failed states | production rescan SLA absent |
| Spoofed extension/MIME | magic-byte detection and declared-MIME comparison | codec/deep format validation limited |
| Corrupt PDF/image | parser/decoder validation | broader parser hardening needed |
| Decompression/resource exhaustion | size, pixel and page limits | no full memory/CPU isolation certification |
| Archive traversal/bombs | archives disabled | archive support unavailable |
| Multipart replay/conflict | idempotent identical chunks, conflicting chunks rejected | direct-to-storage multipart absent |
| IDOR/cross-owner access | server-side Module 05 ownership validation | institution ownership not implemented for media launch |
| Storage-key disclosure | server-generated keys omitted from API | operational logging review still required |
| Public bucket exposure | private adapter design | no real bucket policy certification |
| Signed token leakage/replay | short expiry, user binding, state recheck | token revocation list absent |
| Unauthorized protected delivery | fail-closed original access | entitlement contract absent |
| Provider webhook forgery/replay | HMAC, timestamp tolerance, event deduplication | real provider certification absent |
| FFmpeg injection | no arbitrary command support; video unavailable | isolated worker design not implemented |
| Active content | SVG/HTML not approved launch formats | broader content sniffing review needed |
| Orphaned/missing objects | verification/reconciliation commands | automatic safe repair not implemented |

## Mandatory operational practices

- Use TLS in production.
- Use private buckets and encryption at rest.
- Keep credentials in environment/secrets management only.
- Run processing workers with least privilege and resource quotas.
- Do not log tokens, signed URLs, credentials or private object keys.
- Audit administrative inspection and quarantine actions.
- Treat every uploaded byte as untrusted.

## Known security limitations

The current application-token streaming endpoint is not a CDN-scale delivery control. Token revocation before expiry is not implemented. Development local storage is not a production security boundary. No real production provider, scanner, CDN or video worker has been certified in this workspace.

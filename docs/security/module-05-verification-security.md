# Module 05 Verification Security

- Evidence is represented only by controlled references or future private media asset UUIDs; no files are stored in PostgreSQL.
- Module 11 validation is absent, therefore media-backed evidence fails closed with 503.
- Review decisions require Module 03 permissions; sensitive approval/rejection permissions require MFA/recent authentication according to the permission registry.
- Applicants cannot review or approve themselves.
- Required evidence types are configurable product policy. Empty required evidence fails closed when verification is required.
- Reviewed evidence is retained for audit and cannot be casually deleted.
- Expiry tasks mark expired evidence without deleting history.
- Public endpoints expose no evidence, reviewer notes, legal identifiers or internal references.

Unresolved production dependency: private media scanning, signed access links, retention enforcement and provider-assisted KYC require future Modules 11/44 and a product-selected KYC provider.

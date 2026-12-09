# Verification evidence and media security

Evidence supports controlled references and future media asset references. The media
adapter currently fails closed because Module 11 is absent. No public URL is generated,
no malware scanning is simulated, and no binary storage capability is fabricated.

## Workflow controls

- closed cases cannot accept evidence
- new evidence moves pending/changes-requested cases into review
- reviewers cannot complete verification for records they created
- verification decisions require sensitive Module 03 permissions and security context
- safe metadata only is accepted; evidence payloads must not embed raw secrets or documents

## Retention posture

Expiry tasks mark expired cases. Actual evidence retention/deletion must be implemented
with Module 11 and data-governance policy when those modules exist.

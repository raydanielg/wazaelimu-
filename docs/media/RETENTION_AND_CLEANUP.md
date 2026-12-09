# Retention and Cleanup

## Implemented

- Upload sessions expire after `MEDIA_UPLOAD_SESSION_HOURS`.
- Expired open sessions are marked expired.
- Staging uploads are aborted/cleaned, including provider multipart references where supported.
- Reconciliation detects database object records whose provider object is missing.
- Stale running processing jobs are marked failed after a worker-timeout window.

## Not implemented as policy

There is no complete production asset retention/deletion engine yet. In particular, automatic deletion of rejected uploads, retired renditions, inactive original assets, legal holds, resource-version references and delayed deletion are unresolved.

## Safety rules for future deletion

1. Never delete bytes still referenced by active or historical `ResourceVersion`/media references.
2. Check PostgreSQL references before object deletion; Redis is not evidence of safety.
3. Preserve audit and security evidence according to policy.
4. Use delayed deletion and reconciliation.
5. Never silently delete original or historical assets.
6. Require explicit production policy before automatic destructive repair.

## Provider lifecycle

Bucket lifecycle policies for staging aborts, temporary processing output and archival transitions remain infrastructure decisions and have not been certified.

# Administrative operations

Admin APIs are under `/api/v1/notifications/admin/` and require explicit Module 03 permissions.

Available operational surfaces:

- dashboard and aggregate analytics;
- paginated message inspection;
- delivery inspection and manual retry;
- message cancellation;
- template list/create/update/version/preview/publish/history;
- provider capability inspection;
- category creation/listing;
- schedule creation/listing/cancellation;
- suppression listing/creation/lifting.

Template publish is sensitive and requires MFA/recent authentication through Module 03 permission policy. Published template content is immutable; corrections require a new version. Operators must preview templates with malicious sample input before publication.

Operational actions must be audited and must not expose raw device tokens, OTP payloads or sensitive user content beyond the minimum necessary rendering snapshot.

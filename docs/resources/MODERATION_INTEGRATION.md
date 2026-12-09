# Moderation Integration

Moderation owns reviewer assignment, checklists, notes, rights review, policy decisions, reason codes and appeals. Module 09 owns only the resource-side submission projection.

Submission creates one immutable submitted version and a unique `submission_reference`. Retrying with the same idempotency key returns the existing submission.

Trusted moderation events use the internal service-token endpoint. Allowed projection transitions are explicit and replayed `event_id` values are deduplicated through stored resource events. The endpoint does not allow public users or creators to approve or publish resources.

Current limitations: request signing is shared-secret header based rather than timestamped HMAC body signing; no real moderation service exists yet; reviewer feedback is not yet exposed because moderation does not exist.

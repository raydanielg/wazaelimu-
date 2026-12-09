# Security

- Default authenticated API access; internal intake uses a compared service token.
- Creator endpoints filter by `submitted_by_user`, mitigating cross-creator IDOR.
- Self-review and self-decision are denied.
- Only assigned reviewers may complete checklist responses or decide cases.
- Internal evidence defaults to `visibility=internal`; creator feedback APIs only expose `visibility=creator`.
- Module 10 quarantine blocks normal review; raw storage access is not implemented here.
- Decision synchronization uses distinct callback event IDs for under-review and final projection, relying on Module 09 replay protection.
- Sensitive authorization denials are handled by Module 03 audit behavior.

Known limitations: internal service authentication is shared-token based rather than asymmetric signed requests; queue partition scopes are not fully implemented; conflict-of-interest detection currently covers self-review but not broader organizational/personal conflicts.

# Testing

Primary command:

```bash
pytest apps/resources/tests/test_module09.py -q --no-cov
```

Coverage includes creation, invalid pricing, cross-owner denial, fail-closed media validation, public catalogue exclusion of drafts, archive removal, publication denial without approval, bootstrap idempotency, creator APIs, public slug/detail, locked versions, service-token moderation authentication, contributors, series cycle prevention, slug history, HTML stripping/currency validation, structured API validation errors and a mocked-media end-to-end submission/approval/publication path.

Media provider behavior is mocked because Media Management is absent. That test verifies resource transitions, not real media safety.

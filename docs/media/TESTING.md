# Testing

Focused command:

```bash
pytest apps/media_management/tests/test_module10.py -q --no-cov
```

Full regression command:

```bash
pytest -q --no-cov
```

Current focused coverage: bootstrap, owner validation, idempotency, multipart interruption/resume, chunk/final checksum mismatch, spoofed content, declared-MIME mismatch, EICAR quarantine, scanner-unavailable fail-closed behavior, PNG processing, processing-job idempotency, PDF validation and corruption, unsupported video processor, preview delivery token, protected-original denial, administrative protected delivery, expired delivery token, expiry/cancellation, quota enforcement, API workflow, cross-owner denial, provider webhook signatures/replay/timestamp tampering/redaction and Module 09 submission integration.

Latest focused evidence: **27/27 passed**. Latest full backend evidence: **336/336 passed**.

Real S3, production antivirus, FFmpeg/HLS, CDN, entitlement integration, disaster-recovery and load/provider tests are NOT EXECUTED.

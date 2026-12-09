# Storage Providers

## Provider boundary

Application services use a storage adapter interface rather than scattering SDK calls through models, serializers and views. The adapter contract covers upload initialization, part writes, multipart completion/abort, object existence/metadata, streaming, copy/write/delete and temporary access generation.

## Local adapter

`LocalStorageAdapter` is implemented for development and tests. It stores private objects under `MEDIA_STORAGE_ROOT`, outside static/public web serving. Keys are normalized and server-generated. It is not a production security boundary.

## S3-compatible adapter

`S3CompatibleStorageAdapter` uses boto3 and supports multipart upload, object metadata, copy, encrypted writes, deletion and presigned access generation. Configuration is environment-backed:

- `MEDIA_S3_BUCKET`
- `MEDIA_S3_ENDPOINT_URL`
- `MEDIA_S3_REGION`
- `MEDIA_S3_ACCESS_KEY_ID`
- `MEDIA_S3_SECRET_ACCESS_KEY`

The adapter exists but is **not provider-certified**. No real bucket connectivity, private ACL/policy, versioning, lifecycle, multipart completion, outage behavior or presigned-expiry test has been executed in this workspace. Different S3-compatible providers do not implement every AWS feature identically.

## Required production controls

Before staging/production use, verify:

- private bucket policy and no public listing
- encryption at rest and TLS transport
- object versioning/retention policy
- multipart abort and lifecycle cleanup
- server-side generated keys only
- provider outage behavior
- reconciliation behavior
- backup/restore and region/data-residency requirements

## Current limitation

Direct browser-to-storage multipart upload is not implemented. Uploads are server-mediated chunks. This simplifies authorization and validation but increases application bandwidth and is not the final scale architecture.

# Video Processing

## Current status: not operational

MP4 uploads can be container-signature validated, stored, scanned and tracked, but video transcoding and HLS are not operational. Neither an isolated FFmpeg/HLS worker nor a managed video provider is configured. Video assets intentionally remain non-ready and fail Module 09 readiness validation.

## Required future architecture

A production implementation must provide:

- codec/container/duration probing
- controlled rendition profiles
- isolated untrusted-media workers
- CPU/RAM/time/disk quotas
- safe argument-array invocation with no shell interpolation
- temporary-file isolation and cleanup
- thumbnail and preview generation
- HLS playlist/segment validation where selected
- caption validation and association
- provider callback verification or worker reconciliation
- bounded retries and operational visibility

## Managed provider option

A managed provider requires a real adapter, upload/ingestion flow, playback metadata mapping, signed webhooks, deduplication, outage reconciliation and cost/data-residency approval. Unverified callbacks must never grant entitlement or publish content.

## FFmpeg/HLS option

An FFmpeg pipeline requires controlled command templates and worker isolation. Users must never supply arbitrary FFmpeg commands or output paths. Generated playlists and segments must be validated before becoming ready.

## Captions

Caption file types are represented in validation policy, but production caption review and association with video renditions remain incomplete.

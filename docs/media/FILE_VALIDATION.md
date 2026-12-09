# File Validation

Validation is layered and fail-closed.

## Initiation validation

- Asset type must have an explicitly approved extension allowlist.
- Extension must be approved for that asset type.
- Expected size must be positive and within the lower of global and per-type configured limits.
- Upload purpose must be configured.
- Active-upload quota is enforced before creating another session.

## Transfer validation

- Chunks must be valid base64 in the current server-mediated protocol.
- Chunks must be non-empty and no larger than the negotiated chunk size.
- Non-final chunks must exactly match the negotiated chunk size.
- Optional per-chunk SHA-256 must match the actual bytes.
- Duplicate identical chunks are idempotent; conflicting duplicates are rejected.
- Completion requires a contiguous complete part sequence, exact final byte size and final SHA-256 match when supplied.

## Content validation

MIME/type evidence is derived from bytes, not browser headers. The implementation checks magic bytes for JPEG, PNG, WebP, PDF, MP4, ZIP/EPUB and WebVTT. Declared MIME is compared with detected content and mismatches are rejected.

EPUB uploads must be ZIP containers with a valid `mimetype` entry and `META-INF/container.xml`. PDFs are parsed with pypdf during processing. Images must decode through Pillow. MP4 currently has container-signature validation only; codec/duration probing is not implemented because video processing is not configured.

## Disabled or limited formats

Archive extraction is not implemented and general ZIP upload support is disabled. Audio launch formats are undecided and disabled. Active content such as SVG/HTML is not an approved launch format. EPUB support is partial container validation, not a complete ebook parser certification.

## Corruption and resource controls

Truncated or structurally invalid files fail signature/parser validation or remain non-ready. Image pixel count and PDF page count are bounded. Processing-time and memory isolation for untrusted files still require production worker hardening.

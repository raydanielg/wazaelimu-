# Image Processing

Pillow validates and decodes images, extracts dimensions, enforces maximum pixel count and generates a controlled thumbnail rendition. The original object is never overwritten. Output checksums and dimensions are recorded.

Current profile: `image_thumbnail_standard` with maximum thumbnail dimensions 512×512. Metadata stripping is limited to newly generated thumbnails; full original metadata policy remains a product decision.

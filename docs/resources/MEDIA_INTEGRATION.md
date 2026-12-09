# Media Integration

Media Management owns upload sessions, object storage, malware scanning, checksums, processing, thumbnails, transcoding and delivery URLs. Module 09 stores only stable media asset UUID references and roles.

`MediaIntegrationAdapter.verify_asset_ready()` is currently a fail-closed boundary: it returns not-ready because Media Management is not implemented. Consequently real submission/publication cannot be certified until the media service exists. Tests mock the adapter to verify resource-domain behavior without pretending media infrastructure exists.

Never store public object URLs, private storage keys, credentials or media binaries in Module 09. If media state cannot be verified, submission and publication fail closed.

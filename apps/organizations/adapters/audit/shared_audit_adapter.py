from apps.core.services.audit_service import sanitize_metadata

from .base import SharedAuditAdapter


class SharedOrganizationAuditAdapter(SharedAuditAdapter):
    def sanitize(self, metadata):
        return sanitize_metadata(metadata or {})

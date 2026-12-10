import uuid

from django.db import transaction

from apps.common.exceptions import DomainError
from apps.media_management.services import MediaDeliveryService
from apps.reader_player.integrations.audit import ConsumptionAudit
from apps.reader_player.integrations.entitlements import EntitlementAuthorization
from apps.reader_player.integrations.resources import ResourceConsumptionIntegration
from apps.reader_player.services.events import emit_consumption_event


class DownloadAuthorizationService:
    def __init__(self, *, authorization=None, resources=None, audit=None):
        self.authorization = authorization or EntitlementAuthorization()
        self.resources = resources or ResourceConsumptionIntegration()
        self.audit = audit or ConsumptionAudit()

    def authorize(self, *, user, resource_id, resource_version_id, correlation_id=""):
        decision = self.authorization.check(
            user=user,
            resource_id=resource_id,
            resource_version_id=resource_version_id,
            access_type="download",
        )
        if not decision["allowed"]:
            raise DomainError(
                "Download access is not authorized.",
                code=decision["reason_code"],
                status_code=403,
            )
        content, error = self.resources.reader_asset(
            resource_id=resource_id, version_id=resource_version_id
        )
        if error:
            raise DomainError(
                "Download content is not available.",
                code=error,
                status_code=409,
            )
        with transaction.atomic():
            delivery = MediaDeliveryService().issue_access(
                user,
                content["asset"],
                role="download",
                resource_id=resource_id,
                resource_version_id=resource_version_id,
            )
            emit_consumption_event(
                key=f"resource.download_authorized:{user.pk}:{resource_id}:{resource_version_id}:{uuid.uuid4()}",
                event_type="resource.download_authorized",
                aggregate_reference=resource_id,
                correlation_id=correlation_id,
                payload={
                    "resource_id": str(resource_id),
                    "resource_version_id": str(resource_version_id),
                },
            )
            self.audit.record(
                action="reader.download.authorized",
                user=user,
                object_type="resource",
                object_id=resource_id,
                metadata={"resource_version_id": str(resource_version_id)},
            )
        return delivery

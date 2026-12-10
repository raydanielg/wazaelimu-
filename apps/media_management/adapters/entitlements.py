import uuid

from apps.entitlements.integrations.resources import ResourceIntegration
from apps.entitlements.services.access import EntitlementAccessService


class EntitlementsDeliveryAdapter:
    ACTIONS = {
        "original": "download",
        "download": "download",
        "stream": "stream",
        "video": "stream",
        "audio": "stream",
        "embed": "embed",
        "read": "read",
    }

    def authorize(self, *, user, asset, role, resource_id=None, resource_version_id=None):
        try:
            resource_id = uuid.UUID(str(resource_id)) if resource_id else None
            resource_version_id = (
                uuid.UUID(str(resource_version_id)) if resource_version_id else None
            )
        except (TypeError, ValueError, AttributeError):
            return {"mapped": True, "allowed": False, "reason_code": "INVALID_RESOURCE_CONTEXT"}
        context = ResourceIntegration().media_context(
            asset.id,
            resource_id=resource_id,
            resource_version_id=resource_version_id,
        )
        if context is None:
            if asset.owner_type == "resource":
                return {"mapped": True, "allowed": False, "reason_code": "RESOURCE_MAPPING_REQUIRED"}
            return {"mapped": False, "allowed": False, "reason_code": "NOT_RESOURCE_MEDIA"}
        access_type = self.ACTIONS.get(role)
        if access_type is None:
            return {"mapped": True, "allowed": False, "reason_code": "ACCESS_TYPE_NOT_ALLOWED"}
        result = EntitlementAccessService().check_access(
            user=user,
            resource_id=context["resource_id"],
            resource_version_id=context["resource_version_id"],
            access_type=access_type,
        )
        return {**result, "mapped": True, "access_type": access_type, **context}

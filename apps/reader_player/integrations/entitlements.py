from apps.entitlements.services.access import EntitlementAccessService


class EntitlementAuthorization:
    def check(self, *, user, resource_id, resource_version_id, access_type):
        return EntitlementAccessService().check_access(
            user=user,
            resource_id=resource_id,
            resource_version_id=resource_version_id,
            access_type=access_type,
        )

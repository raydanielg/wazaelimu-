from apps.access_control.services.scope_service import ScopeService


class OwnershipService:
    def is_object_owner(self, user, obj):
        owner_id = ScopeService().object_owner_id(obj)
        return bool(owner_id and user.is_authenticated and str(owner_id) == str(user.id))

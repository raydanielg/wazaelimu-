import uuid

from apps.access_control.constants import GLOBAL_SCOPE_ID
from apps.access_control.exceptions import AccessControlValidationError
from apps.access_control.models import ScopeDefinition

ZERO_SCOPE = uuid.UUID(GLOBAL_SCOPE_ID)


class ScopeService:
    ownership_resolvers = {}
    scope_resolvers = {}

    def register_scope_definition(self, data, actor=None):
        scope, _ = ScopeDefinition.objects.update_or_create(
            code=data["code"],
            defaults={
                "name": data.get("name", data["code"]), "description": data.get("description", ""),
                "scope_type": data["scope_type"], "supported_module": data.get("supported_module", ""),
                "is_active": data.get("is_active", True),
            },
        )
        return scope

    def validate_scope(self, scope_type, scope_id=None):
        scope_id = uuid.UUID(str(scope_id)) if scope_id else ZERO_SCOPE
        if scope_type in ("global", "self"):
            return scope_type, ZERO_SCOPE
        if scope_id == ZERO_SCOPE:
            raise AccessControlValidationError("A non-global scope requires a concrete scope identifier.")
        definition = ScopeDefinition.objects.filter(scope_type=scope_type, is_active=True).first()
        if definition is None:
            raise AccessControlValidationError("The requested scope type is not registered or active.")
        resolver = self.scope_resolvers.get(scope_type)
        if resolver is None:
            raise AccessControlValidationError("No authoritative scope resolver is registered for this scope type.")
        if not resolver(scope_id):
            raise AccessControlValidationError("The requested scope does not exist or is not active.")
        return scope_type, scope_id

    def register_scope_resolver(self, scope_type, resolver):
        self.scope_resolvers[scope_type] = resolver

    def register_ownership_resolver(self, model_label, resolver):
        self.ownership_resolvers[model_label] = resolver

    def object_owner_id(self, obj):
        resolver = self.ownership_resolvers.get(obj._meta.label_lower)
        if resolver:
            return resolver(obj)
        for field in ("user_id", "owner_id", "creator_id", "author_id", "customer_id"):
            if hasattr(obj, field):
                return getattr(obj, field)
        for field in ("user", "owner", "creator", "author", "customer"):
            if hasattr(obj, field):
                related = getattr(obj, field)
                return getattr(related, "id", None)
        return None

    def object_scope(self, obj):
        if hasattr(obj, "tenant_scope_type") and hasattr(obj, "tenant_scope_id"):
            return obj.tenant_scope_type, obj.tenant_scope_id
        return "resource", obj.id

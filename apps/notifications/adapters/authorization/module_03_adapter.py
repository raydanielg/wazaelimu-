from apps.access_control.services.authorization_service import AuthorizationService


class Module03AuthorizationAdapter:
    def has_permission(self, user, permission, context=None):
        return AuthorizationService().has_permission(user, permission, context=context)

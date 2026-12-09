from functools import wraps

from apps.access_control.exceptions import PermissionDeniedError
from apps.access_control.services.authorization_service import AuthorizationService


def require_permission(permission_code):
    def decorator(func):
        @wraps(func)
        def wrapper(user, *args, **kwargs):
            if not AuthorizationService().has_permission(user, permission_code):
                raise PermissionDeniedError()
            return func(user, *args, **kwargs)
        return wrapper
    return decorator

from apps.common.responses.standard import error_response
from apps.identity.middleware.authentication_context import JWTSessionAuthentication

EXEMPT_PREFIXES = (
    "/api/v1/core/health/",
    "/api/v1/core/public/maintenance",
    "/api/v1/core/public/status",
    "/api/schema",
    "/api/docs",
    "/api/redoc",
    "/admin/",
    "/static/",
)


def operational_request_user(request):
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        return user

    forced_user = getattr(request, "_force_auth_user", None)
    if forced_user is not None and getattr(forced_user, "is_authenticated", False):
        return forced_user

    if "HTTP_AUTHORIZATION" in request.META:
        try:
            authenticated = JWTSessionAuthentication().authenticate(request)
        except Exception:
            authenticated = None
        if authenticated is not None:
            return authenticated[0]
    return None


class MaintenanceMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.path.startswith("/api/") or request.path.startswith(EXEMPT_PREFIXES):
            return self.get_response(request)

        from apps.core.services.maintenance_service import MaintenanceService

        active = MaintenanceService().evaluate_request(path=request.path)
        if not active:
            return self.get_response(request)

        if any(request.path.startswith(prefix) for prefix in active.allowed_route_prefixes or []):
            return self.get_response(request)

        user = operational_request_user(request)
        if user is not None and (user.is_staff or user.has_perm("core.activate_maintenance")):
            return self.get_response(request)

        return error_response(
            "PLATFORM_MAINTENANCE",
            active.public_message or "Waza Elimu is temporarily unavailable.",
            status_code=503,
            details={
                "retryable": True,
                "maintenance": {
                    "status": active.status,
                    "expected_completion": active.expected_ends_at.isoformat()
                    if active.expected_ends_at
                    else None,
                },
            },
            request=request,
        )

from apps.access_control.services.authorization_service import AuthorizationService


class AuthorizationContextMiddleware:
    """Attach the server-side authorization service to each request without authenticating users."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.authorization_service = AuthorizationService()
        return self.get_response(request)

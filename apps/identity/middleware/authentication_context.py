from rest_framework.authentication import BaseAuthentication

from apps.identity.exceptions import TokenError
from apps.identity.models import User
from apps.identity.services.session_service import SessionService
from apps.identity.services.token_service import TokenService


class JWTSessionAuthentication(BaseAuthentication):
    keyword = "Bearer"

    def authenticate_header(self, request):
        return 'Bearer realm="waza-elimu"'

    def authenticate(self, request):
        header = request.META.get("HTTP_AUTHORIZATION", "")
        if not header.startswith(self.keyword + " "):
            return None
        token = header.split(" ", 1)[1].strip()
        claims = TokenService().decode_token(token, expected_type="access")
        user = User.objects.filter(pk=claims.get("sub"), is_active=True).first()
        if user is None:
            raise TokenError("Token subject is invalid.")
        if int(claims.get("token_version", 0)) != user.token_version:
            raise TokenError("Token is no longer valid.")
        session = SessionService().validate_active_session(claims.get("session_id"))
        if session.user_id != user.id:
            raise TokenError("Token session binding is invalid.")
        request.auth_session = session
        request.auth_claims = claims
        return user, claims


try:
    from drf_spectacular.extensions import OpenApiAuthenticationExtension

    class JWTSessionAuthenticationScheme(OpenApiAuthenticationExtension):
        target_class = "apps.identity.middleware.authentication_context.JWTSessionAuthentication"
        name = "BearerAuth"

        def get_security_definition(self, auto_schema):
            return {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}
except ImportError:  # pragma: no cover - drf-spectacular is a required project dependency
    pass

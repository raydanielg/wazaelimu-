from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401,F403

if SECRET_KEY == "development-only-insecure-key":  # noqa: F405,S105
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must be configured in production.")
if not globals().get("IDENTITY_MFA_ENCRYPTION_KEY"):
    raise ImproperlyConfigured("IDENTITY_MFA_ENCRYPTION_KEY must be configured in production.")
if not globals().get("IDENTITY_JWT_SIGNING_KEY") and not globals().get("IDENTITY_JWT_SIGNING_KEYS"):
    raise ImproperlyConfigured("IDENTITY_JWT_SIGNING_KEY or IDENTITY_JWT_SIGNING_KEYS must be configured in production.")

DEBUG = False
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

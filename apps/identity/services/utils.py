import base64
import hashlib
import hmac
import secrets

from cryptography.fernet import Fernet
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from apps.identity.exceptions import IdentityValidationError


def secret_digest(value: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), value.encode(), hashlib.sha256).hexdigest()


def random_code(length=6) -> str:
    return "".join(secrets.choice("0123456789") for _ in range(length))


def random_token(bytes_count=48) -> str:
    return secrets.token_urlsafe(bytes_count)


def fernet():
    configured = getattr(settings, "IDENTITY_MFA_ENCRYPTION_KEY", "")
    if configured:
        key = configured.encode()
    else:
        key = base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode()).digest())
    return Fernet(key)


def encrypt_value(value: str) -> str:
    return fernet().encrypt(value.encode()).decode()


def decrypt_value(value: str) -> str:
    return fernet().decrypt(value.encode()).decode()


def client_ip(request):
    return request.META.get("REMOTE_ADDR")


def enforce_rate_limit(name: str, subject: str, limit: int, window_seconds: int):
    key = f"identity-rate:{name}:{secret_digest(subject)}"
    if cache.add(key, 1, timeout=window_seconds):
        return
    count = int(cache.incr(key))
    if count > limit:
        raise IdentityValidationError(
            "Too many attempts. Please try again later.", code="RATE_LIMITED", status_code=429
        )


def now():
    return timezone.now()

import uuid
from datetime import timedelta

import jwt
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.identity.exceptions import TokenError
from apps.identity.models import RefreshTokenRecord
from apps.identity.services.policy import policy_value
from apps.identity.services.security_event_service import SecurityEventService
from apps.identity.services.utils import random_token, secret_digest


class TokenService:
    @property
    def access_minutes(self):
        return policy_value(
            "identity.tokens",
            "access_minutes",
            getattr(settings, "IDENTITY_ACCESS_TOKEN_MINUTES", 10),
        )

    @property
    def refresh_days(self):
        return policy_value(
            "identity.tokens", "refresh_days", getattr(settings, "IDENTITY_REFRESH_TOKEN_DAYS", 7)
        )

    def signing_keys(self):
        configured = getattr(settings, "IDENTITY_JWT_SIGNING_KEYS", []) or []
        keys = []
        for index, item in enumerate(configured):
            if ":" in item:
                key_id, secret = item.split(":", 1)
            else:
                key_id, secret = f"key-{index + 1}", item
            if secret:
                keys.append((key_id, secret))
        if not keys:
            keys.append(
                (
                    "default",
                    getattr(settings, "IDENTITY_JWT_SIGNING_KEY", "") or settings.SECRET_KEY,
                )
            )
        return keys

    def signing_key(self):
        return self.signing_keys()[0][1]

    def _encode(self, claims):
        key_id, secret = self.signing_keys()[0]
        issuer = getattr(settings, "IDENTITY_JWT_ISSUER", "")
        audience = getattr(settings, "IDENTITY_JWT_AUDIENCE", "")
        if issuer:
            claims = {**claims, "iss": issuer}
        if audience:
            claims = {**claims, "aud": audience}
        return jwt.encode(claims, secret, algorithm="HS256", headers={"kid": key_id})

    def decode_token(self, token, expected_type="access"):
        keys = self.signing_keys()
        try:
            header = jwt.get_unverified_header(token)
            key_id = header.get("kid")
            candidate_keys = (
                [secret for configured_id, secret in keys if configured_id == key_id]
                if key_id
                else []
            )
            candidate_keys.extend(
                secret for _configured_id, secret in keys if secret not in candidate_keys
            )
            claims = None
            last_error = None
            for secret in candidate_keys:
                try:
                    decode_options = {"require": ["exp", "iat", "jti", "sub"]}
                    issuer = getattr(settings, "IDENTITY_JWT_ISSUER", "")
                    audience = getattr(settings, "IDENTITY_JWT_AUDIENCE", "")
                    claims = jwt.decode(
                        token,
                        secret,
                        algorithms=["HS256"],
                        options=decode_options,
                        issuer=issuer or None,
                        audience=audience or None,
                    )
                    break
                except jwt.PyJWTError as exc:
                    last_error = exc
            if claims is None:
                raise last_error or jwt.PyJWTError(
                    "No configured JWT verification key accepted the token."
                )
        except jwt.PyJWTError as exc:
            raise TokenError("Token is invalid or expired.") from exc
        if claims.get("type") != expected_type:
            raise TokenError("Token type is invalid.")
        return claims

    def encode_limited_token(self, claims):
        return self._encode(claims)

    def issue_access_token(self, user, session, mfa=False):
        now = timezone.now()
        return self._encode(
            {
                "sub": str(user.id),
                "user_id": str(user.id),
                "session_id": str(session.session_identifier),
                "jti": str(uuid.uuid4()),
                "type": "access",
                "iat": int(now.timestamp()),
                "exp": int((now + timedelta(minutes=self.access_minutes)).timestamp()),
                "auth_time": int(session.created_at.timestamp()),
                "mfa": bool(mfa),
                "token_version": user.token_version,
            }
        )

    def issue_refresh_token(self, user, session, family_id=None):
        raw = random_token()
        record = RefreshTokenRecord.objects.create(
            user=user,
            session=session,
            family_id=family_id or uuid.uuid4(),
            token_hash=secret_digest(raw),
            expires_at=timezone.now() + timedelta(days=self.refresh_days),
        )
        return raw, record

    def issue_token_pair(self, user, session, mfa=False, family_id=None):
        refresh, record = self.issue_refresh_token(user, session, family_id)
        return {
            "access": self.issue_access_token(user, session, mfa),
            "refresh": refresh,
            "access_expires_in": self.access_minutes * 60,
            "refresh_expires_in": self.refresh_days * 86400,
            "token_type": "Bearer",
            "session_id": str(session.session_identifier),
        }, record

    def validate_token_family(self, record):
        return bool(
            record
            and not record.revoked_at
            and not record.replaced_by
            and record.expires_at > timezone.now()
            and record.session.status == "active"
        )

    def revoke_token(self, record, reason="revoked"):
        record.revoked_at = timezone.now()
        record.revoked_reason = reason
        record.save(update_fields=("revoked_at", "revoked_reason"))
        return record

    def detect_refresh_reuse(self, record, request=None):
        RefreshTokenRecord.objects.select_for_update().filter(
            family_id=record.family_id, revoked_at__isnull=True
        ).update(revoked_at=timezone.now(), revoked_reason="refresh_reuse_detected")
        SecurityEventService().record_suspicious_activity(
            record.user,
            request,
            {"reason": "refresh_reuse_detected", "family_id": str(record.family_id)},
        )
        return True

    def rotate_refresh_token(self, raw_token, request=None):
        if not raw_token:
            raise TokenError("Refresh token is required.")
        token_hash = secret_digest(raw_token)
        failure = None
        result = None
        with transaction.atomic():
            record = (
                RefreshTokenRecord.objects.select_for_update()
                .select_related("user", "session")
                .filter(token_hash=token_hash)
                .first()
            )
            if record is None:
                failure = TokenError("Refresh token is invalid or expired.")
            elif record.revoked_at or record.replaced_by:
                self.detect_refresh_reuse(record, request)
                failure = TokenError("Refresh token reuse was detected. Please sign in again.")
            elif not self.validate_token_family(record):
                failure = TokenError("Refresh token is invalid or expired.")
            else:
                pair, new_record = self.issue_token_pair(
                    record.user,
                    record.session,
                    mfa=bool(record.session.mfa_verified_at),
                    family_id=record.family_id,
                )
                record.replaced_by = new_record.id
                record.rotated_at = timezone.now()
                record.revoked_at = timezone.now()
                record.revoked_reason = "rotated"
                record.save(
                    update_fields=("replaced_by", "rotated_at", "revoked_at", "revoked_reason")
                )
                result = (pair, record.user, record.session)
        if failure is not None:
            raise failure
        return result

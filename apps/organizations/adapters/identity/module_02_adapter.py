from apps.organizations.exceptions import OrganizationValidationError

from .base import IdentityAdapter


class Module02IdentityAdapter(IdentityAdapter):
    def validate_existing_user(self, user):
        if not user or not getattr(user, "is_authenticated", False) or not user.is_active:
            raise OrganizationValidationError(
                "An active Waza Elimu identity is required.",
                code="IDENTITY_REQUIRED",
                status_code=401,
            )
        if getattr(user, "account_status", "active") != "active":
            raise OrganizationValidationError(
                "The user account is not active.", code="IDENTITY_NOT_ACTIVE", status_code=403
            )
        return user

    def requires_verified_identity(self, user):
        self.validate_existing_user(user)
        if not getattr(user, "is_verified", False):
            raise OrganizationValidationError(
                "The user identity must be verified before this operation.",
                code="IDENTITY_VERIFICATION_REQUIRED",
                status_code=403,
            )
        return user

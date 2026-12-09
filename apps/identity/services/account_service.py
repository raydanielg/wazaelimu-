from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.identity.exceptions import AccountStateError, IdentityConflictError
from apps.identity.models import User
from apps.identity.services.security_event_service import SecurityEventService
from apps.identity.services.session_service import SessionService
from apps.identity.services.verification_service import VerificationService


class AccountService:
    allowed_transitions = {
        "pending_verification": {"active", "closed"},
        "active": {"temporarily_locked", "suspended", "deactivated", "closed"},
        "temporarily_locked": {"active", "suspended", "closed"},
        "suspended": {"active", "closed"},
        "deactivated": {"active", "closed"},
        "closed": set(),
    }

    def transition(self, user, target, actor=None, request=None):
        if target not in self.allowed_transitions.get(user.account_status, set()):
            raise AccountStateError("The requested account state transition is not allowed.")
        user.account_status = target
        user.save(update_fields=("account_status", "updated_at"))
        return user

    def activate_account(self, user, request=None):
        return self.transition(user, "active", request=request)

    def lock_account(self, user, request=None):
        user = self.transition(user, "temporarily_locked", request=request)
        SecurityEventService().record_event("account_locked", user, request)
        return user

    def suspend_account(self, user, request=None):
        user = self.transition(user, "suspended", request=request)
        SessionService().revoke_all_sessions(user, "account_suspended")
        return user

    def deactivate_account(self, user, request=None):
        user = self.transition(user, "deactivated", request=request)
        SessionService().revoke_all_sessions(user, "account_deactivated")
        return user

    def reactivate_account(self, user, request=None):
        if user.account_status != "deactivated":
            raise AccountStateError("Only deactivated accounts can use self-service reactivation.")
        return self.transition(user, "active", request=request)

    def request_contact_change(self, user, new_value, contact_type, request=None):
        normalized = (
            User.objects.normalize_email_identifier(new_value)
            if contact_type == "email"
            else User.objects.normalize_phone_identifier(new_value)
        )
        lookup = {"email": normalized} if contact_type == "email" else {"phone_number": normalized}
        if User.objects.filter(**lookup).exclude(pk=user.pk).exists():
            raise IdentityConflictError("The requested contact identifier is already in use.")
        purpose = f"{contact_type}_change"
        challenge, dev_code = VerificationService().create_otp(
            normalized, contact_type, purpose, user=user, request=request
        )
        return challenge, dev_code, normalized

    def change_email(self, user, new_email, code=None, request=None):
        if code:
            VerificationService().verify_otp(
                new_email, "email", "email_change", code, request, expected_user=user
            )
            return self.apply_contact_change(user, new_email, "email", request)
        return self.request_contact_change(user, new_email, "email", request)

    def change_phone(self, user, new_phone, code=None, request=None):
        if code:
            VerificationService().verify_otp(
                new_phone, "phone", "phone_change", code, request, expected_user=user
            )
            return self.apply_contact_change(user, new_phone, "phone", request)
        return self.request_contact_change(user, new_phone, "phone", request)

    def apply_contact_change(self, user, new_value, contact_type, request=None):
        normalized = (
            User.objects.normalize_email_identifier(new_value)
            if contact_type == "email"
            else User.objects.normalize_phone_identifier(new_value)
        )
        old_value = user.email if contact_type == "email" else user.phone_number
        try:
            with transaction.atomic():
                if contact_type == "email":
                    user.email = normalized
                    user.email_verified_at = timezone.now()
                else:
                    user.phone_number = normalized
                    user.phone_verified_at = timezone.now()
                user.save(
                    update_fields=(
                        contact_type if contact_type == "email" else "phone_number",
                        f"{contact_type}_verified_at",
                        "updated_at",
                    )
                )
        except IntegrityError as exc:
            raise IdentityConflictError(
                "The requested contact identifier is already in use."
            ) from exc
        SecurityEventService().record_event(
            "contact_changed", user, request, metadata={"contact_type": contact_type}
        )
        if old_value and old_value != normalized:
            from apps.identity.tasks.notification_tasks import (
                send_identity_security_notification_task,
            )

            transaction.on_commit(
                lambda: send_identity_security_notification_task.delay(
                    str(user.id), "contact_changed", old_value
                )
            )
        return user

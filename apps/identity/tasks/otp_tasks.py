import logging

from celery import shared_task
from celery.exceptions import MaxRetriesExceededError

from apps.identity.models import OTPChallenge
from apps.identity.services.security_event_service import SecurityEventService
from apps.identity.services.utils import decrypt_value
from apps.identity.services.verification_service import VerificationService

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def expire_otps_task(self):
    try:
        count = VerificationService().expire_challenges()
        return {"expired_otps": count}
    except Exception as exc:
        logger.exception("Failed to expire OTP challenges")
        raise self.retry(exc=exc) from exc


def _deliver_otp(task, challenge_id, encrypted_code):
    challenge = OTPChallenge.objects.filter(pk=challenge_id).first()
    if challenge is None or challenge.status != "pending":
        return {"delivered": False, "reason": "challenge_not_pending"}
    try:
        service = VerificationService()
        destination = decrypt_value(challenge.destination_ciphertext)
        service._adapter(challenge.destination_type).send(
            destination, decrypt_value(encrypted_code), challenge.purpose
        )
    except Exception as exc:
        logger.exception(
            "OTP delivery failed",
            extra={"challenge_id": str(challenge_id), "purpose": challenge.purpose},
        )

        def mark_failed():
            challenge.status = "failed"
            challenge.save(update_fields=("status",))
            SecurityEventService().record_event(
                "otp_failed",
                challenge.user,
                status="failure",
                severity="warning",
                metadata={"purpose": challenge.purpose, "reason": "delivery_failed"},
            )
            return {"delivered": False, "reason": "delivery_failed"}

        max_retries = getattr(task, "max_retries", 3) or 3
        if getattr(task.request, "retries", 0) >= max_retries:
            return mark_failed()
        try:
            raise task.retry(exc=exc) from exc
        except MaxRetriesExceededError:
            return mark_failed()
    SecurityEventService().record_event(
        "otp_sent",
        challenge.user,
        metadata={"purpose": challenge.purpose, "destination_type": challenge.destination_type},
    )
    return {"delivered": True, "challenge_id": str(challenge.id)}


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def send_verification_otp_task(self, challenge_id, encrypted_code):
    return _deliver_otp(self, challenge_id, encrypted_code)


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def send_password_reset_otp_task(self, challenge_id, encrypted_code):
    return _deliver_otp(self, challenge_id, encrypted_code)

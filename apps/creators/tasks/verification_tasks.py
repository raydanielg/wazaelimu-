from celery import shared_task
from django.utils import timezone

from apps.creators.models import (
    CreatorVerificationEvidence,
    PublisherMembership,
    PublisherVerificationEvidence,
)


@shared_task(bind=True, max_retries=2, default_retry_delay=300)
def expire_verification_evidence(self):
    today = timezone.now().date()
    creator = CreatorVerificationEvidence.objects.filter(expiry_date__lt=today, verification_status="verified").update(verification_status="expired")
    publisher = PublisherVerificationEvidence.objects.filter(expiry_date__lt=today, verification_status="verified").update(verification_status="expired")
    return {"creator_expired": creator, "publisher_expired": publisher}


@shared_task(bind=True, max_retries=2, default_retry_delay=300)
def expire_publisher_invitations(self):
    count = PublisherMembership.objects.filter(status="pending", invitation_expires_at__lte=timezone.now()).update(status="expired")
    return {"expired_invitations": count}

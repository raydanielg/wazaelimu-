from django.db import transaction
from django.utils import timezone

from apps.core.middleware.request_context_middleware import get_correlation_id
from apps.creators.exceptions import CreatorValidationError
from apps.creators.models import (
    CreatorAgreementAcceptance,
    CreatorAgreementVersion,
    PublisherAgreementAcceptance,
    PublisherAgreementVersion,
)
from apps.creators.services.audit_service import record_event


class AgreementService:
    def required_versions_for(self, version_model):
        now = timezone.now()
        return version_model.objects.filter(status="published", is_required=True, effective_from__lte=now).filter(
            models_q_effective_until(now)
        ).order_by("agreement_code", "language", "-effective_from")

    def accept(self, user, profile, agreement_version, acceptance_model, request=None, explicit_acceptance=False):
        if not explicit_acceptance:
            raise CreatorValidationError("Explicit affirmative agreement acceptance is required.")
        now = timezone.now()
        if agreement_version.status != "published" or agreement_version.effective_from > now:
            raise CreatorValidationError("Only published effective agreement versions can be accepted.")
        if agreement_version.effective_until and agreement_version.effective_until <= now:
            raise CreatorValidationError("This agreement version is no longer effective.")
        profile_field = "creator_profile" if acceptance_model is CreatorAgreementAcceptance else "publisher_profile"
        with transaction.atomic():
            acceptance, created = acceptance_model.objects.get_or_create(
                **{profile_field: profile}, agreement_version=agreement_version,
                defaults={
                    "accepted_by": user,
                    "accepted_ip": request.META.get("REMOTE_ADDR") if request else None,
                    "user_agent_summary": (request.META.get("HTTP_USER_AGENT", "") if request else "")[:250],
                    "content_hash_snapshot": agreement_version.content_hash,
                    "correlation_id": get_correlation_id() or "",
                },
            )
            if not created and acceptance.content_hash_snapshot != agreement_version.content_hash:
                raise CreatorValidationError("Agreement content changed after acceptance; explicit re-acceptance is required.")
            if created:
                record_event("agreement.accepted", user, user, profile, metadata={"agreement": agreement_version.agreement_code, "version": agreement_version.version, "language": agreement_version.language})
            return acceptance

    def required_accepted(self, profile, version_model, acceptance_model):
        profile_field = "creator_profile" if acceptance_model is CreatorAgreementAcceptance else "publisher_profile"
        accepted = set(acceptance_model.objects.filter(**{profile_field: profile}).values_list("agreement_version_id", flat=True))
        required = list(self.required_versions_for(version_model))
        missing = [version for version in required if version.id not in accepted]
        return not missing, missing


def models_q_effective_until(now):
    from django.db.models import Q
    return Q(effective_until__isnull=True) | Q(effective_until__gt=now)


class CreatorAgreementService(AgreementService):
    def required_versions(self):
        return super().required_versions_for(CreatorAgreementVersion)

    def accept_creator(self, user, profile, version, request=None, explicit_acceptance=False):
        return self.accept(user, profile, version, CreatorAgreementAcceptance, request, explicit_acceptance)

    def creator_requirements_met(self, profile):
        return self.required_accepted(profile, CreatorAgreementVersion, CreatorAgreementAcceptance)


class PublisherAgreementService(AgreementService):
    def required_versions(self):
        return super().required_versions_for(PublisherAgreementVersion)

    def accept_publisher(self, user, profile, version, request=None, explicit_acceptance=False):
        return self.accept(user, profile, version, PublisherAgreementAcceptance, request, explicit_acceptance)

    def publisher_requirements_met(self, profile):
        return self.required_accepted(profile, PublisherAgreementVersion, PublisherAgreementAcceptance)

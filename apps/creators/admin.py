from django.contrib import admin

from apps.creators.models import (
    CreatorAgreementAcceptance,
    CreatorAgreementVersion,
    CreatorApplication,
    CreatorOnboardingEvent,
    CreatorProfile,
    CreatorStatusHistory,
    CreatorVerificationCase,
    CreatorVerificationEvidence,
    PublisherAgreementAcceptance,
    PublisherAgreementVersion,
    PublisherApplication,
    PublisherMembership,
    PublisherProfile,
    PublisherStatusHistory,
    PublisherVerificationCase,
    PublisherVerificationEvidence,
)


class ReadOnlyHistoricalAdmin(admin.ModelAdmin):
    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CreatorProfile)
class CreatorProfileAdmin(admin.ModelAdmin):
    list_display = ("creator_code", "public_creator_name", "user", "creator_type", "verification_status", "application_status", "operational_status", "created_at")
    list_filter = ("creator_type", "verification_status", "application_status", "operational_status")
    search_fields = ("creator_code", "public_creator_name", "public_slug", "user__email", "user__phone_number")
    readonly_fields = ("id", "creator_code", "verification_status", "application_status", "operational_status", "approved_at", "approved_by", "suspended_at", "suspended_by", "payout_profile_reference", "created_at", "updated_at")


@admin.register(CreatorApplication)
class CreatorApplicationAdmin(admin.ModelAdmin):
    list_display = ("application_reference", "applicant_user", "creator_type", "status", "submitted_at", "decision_at")
    list_filter = ("status", "creator_type")
    search_fields = ("application_reference", "proposed_public_name", "applicant_user__email")
    readonly_fields = ("id", "application_reference", "submitted_snapshot", "submitted_at", "decision_at", "decision_by", "created_at", "updated_at")


@admin.register(CreatorVerificationCase)
class CreatorVerificationCaseAdmin(admin.ModelAdmin):
    list_display = ("case_reference", "creator_profile", "verification_type", "status", "assigned_reviewer", "completed_at")
    list_filter = ("status", "verification_type", "verification_method")
    search_fields = ("case_reference", "creator_profile__creator_code", "creator_profile__public_creator_name")
    readonly_fields = ("id", "case_reference", "submitted_at", "started_at", "completed_at", "reviewed_by", "created_at", "updated_at")


@admin.register(CreatorVerificationEvidence)
class CreatorEvidenceAdmin(ReadOnlyHistoricalAdmin):
    list_display = ("id", "verification_case", "evidence_type", "verification_status", "submitted_at", "reviewed_at")
    list_filter = ("evidence_type", "verification_status")
    search_fields = ("verification_case__case_reference", "evidence_reference")


@admin.register(CreatorAgreementVersion)
class CreatorAgreementVersionAdmin(admin.ModelAdmin):
    list_display = ("agreement_code", "title", "version", "language", "status", "is_required", "effective_from")
    list_filter = ("status", "language", "is_required")
    search_fields = ("agreement_code", "title", "version", "content_hash")
    readonly_fields = ("id", "content_hash", "created_at")


@admin.register(CreatorAgreementAcceptance)
class CreatorAgreementAcceptanceAdmin(ReadOnlyHistoricalAdmin):
    list_display = ("creator_profile", "agreement_version", "accepted_by", "accepted_at")
    search_fields = ("creator_profile__creator_code", "agreement_version__agreement_code", "accepted_by__email")


@admin.register(CreatorStatusHistory)
class CreatorStatusHistoryAdmin(ReadOnlyHistoricalAdmin):
    list_display = ("creator_profile", "previous_status", "new_status", "actor", "created_at")
    list_filter = ("new_status", "reason_code")


@admin.register(PublisherProfile)
class PublisherProfileAdmin(admin.ModelAdmin):
    list_display = ("publisher_code", "public_publisher_name", "legal_business_name", "publisher_type", "verification_status", "application_status", "operational_status")
    list_filter = ("publisher_type", "verification_status", "application_status", "operational_status", "country_code")
    search_fields = ("publisher_code", "public_publisher_name", "legal_business_name", "public_slug")
    readonly_fields = ("id", "publisher_code", "business_registration_reference", "tax_reference", "verification_status", "application_status", "operational_status", "approved_at", "approved_by", "created_at", "updated_at")


@admin.register(PublisherApplication)
class PublisherApplicationAdmin(admin.ModelAdmin):
    list_display = ("application_reference", "applicant_user", "proposed_publisher_name", "status", "submitted_at", "decision_at")
    list_filter = ("status", "publisher_type", "country_code")
    search_fields = ("application_reference", "proposed_publisher_name", "proposed_legal_business_name", "applicant_user__email")
    readonly_fields = ("id", "application_reference", "submitted_snapshot", "submitted_at", "decision_at", "decision_by", "created_at", "updated_at")


@admin.register(PublisherVerificationCase)
class PublisherVerificationCaseAdmin(admin.ModelAdmin):
    list_display = ("case_reference", "publisher_profile", "verification_type", "status", "assigned_reviewer", "completed_at")
    list_filter = ("status", "verification_type")
    search_fields = ("case_reference", "publisher_profile__publisher_code")


@admin.register(PublisherVerificationEvidence)
class PublisherEvidenceAdmin(ReadOnlyHistoricalAdmin):
    list_display = ("id", "verification_case", "evidence_type", "verification_status", "submitted_at")
    list_filter = ("evidence_type", "verification_status")


@admin.register(PublisherMembership)
class PublisherMembershipAdmin(admin.ModelAdmin):
    list_display = ("publisher", "user", "membership_type", "status", "invited_by", "accepted_at", "revoked_at")
    list_filter = ("membership_type", "status")
    search_fields = ("publisher__publisher_code", "publisher__public_publisher_name", "user__email")
    readonly_fields = ("id", "rbac_assignment_reference", "created_at", "updated_at")


@admin.register(PublisherAgreementVersion)
class PublisherAgreementVersionAdmin(CreatorAgreementVersionAdmin):
    pass


@admin.register(PublisherAgreementAcceptance)
class PublisherAgreementAcceptanceAdmin(ReadOnlyHistoricalAdmin):
    list_display = ("publisher_profile", "agreement_version", "accepted_by", "accepted_at")


@admin.register(PublisherStatusHistory)
class PublisherStatusHistoryAdmin(ReadOnlyHistoricalAdmin):
    list_display = ("publisher_profile", "previous_status", "new_status", "actor", "created_at")


@admin.register(CreatorOnboardingEvent)
class CreatorOnboardingEventAdmin(ReadOnlyHistoricalAdmin):
    list_display = ("event_type", "actor", "subject_user", "target_type", "target_id", "created_at")
    list_filter = ("event_type", "target_type")
    search_fields = ("event_type", "correlation_id")

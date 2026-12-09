from rest_framework import serializers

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


class CreatorProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = CreatorProfile
        fields = (
            "id", "creator_code", "public_slug", "public_creator_name", "professional_title",
            "professional_biography", "expertise_summary", "public_avatar_asset_reference",
            "professional_website_url", "creator_type", "verification_status", "application_status",
            "operational_status", "public_profile_status", "approved_at", "created_at", "updated_at",
        )
        read_only_fields = ("id", "creator_code", "verification_status", "application_status", "operational_status", "approved_at", "created_at", "updated_at")


class PublicCreatorSerializer(serializers.ModelSerializer):
    verified = serializers.SerializerMethodField()

    class Meta:
        model = CreatorProfile
        fields = ("public_slug", "public_creator_name", "professional_title", "professional_biography", "expertise_summary", "public_avatar_asset_reference", "professional_website_url", "creator_type", "verified")

    def get_verified(self, obj) -> bool:
        return obj.verification_status == "verified" and obj.application_status == "approved" and obj.operational_status == "active"


class CreatorApplicationSerializer(serializers.ModelSerializer):
    class Meta:
        model = CreatorApplication
        fields = (
            "id", "application_reference", "application_version", "creator_type", "proposed_public_name",
            "professional_title", "biography", "expertise_summary", "website_url", "application_data",
            "submitted_at", "status", "decision_at", "decision_reason_code", "decision_notes", "created_at", "updated_at",
        )
        read_only_fields = ("id", "application_reference", "application_version", "submitted_at", "status", "decision_at", "decision_reason_code", "decision_notes", "created_at", "updated_at")


class AdminCreatorApplicationSerializer(CreatorApplicationSerializer):
    applicant_user = serializers.UUIDField(source="applicant_user_id")
    assigned_reviewer = serializers.UUIDField(source="assigned_reviewer_id")
    decision_by = serializers.UUIDField(source="decision_by_id")
    submitted_snapshot = serializers.JSONField()

    class Meta(CreatorApplicationSerializer.Meta):
        fields = CreatorApplicationSerializer.Meta.fields + ("applicant_user", "assigned_reviewer", "decision_by", "submitted_snapshot")


class CreatorVerificationCaseSerializer(serializers.ModelSerializer):
    class Meta:
        model = CreatorVerificationCase
        fields = ("id", "case_reference", "verification_type", "status", "verification_method", "submitted_at", "started_at", "completed_at", "decision_reason_code", "policy_version", "created_at", "updated_at")


class CreatorEvidenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = CreatorVerificationEvidence
        fields = ("id", "evidence_type", "media_asset_reference", "evidence_reference", "issuing_authority_reference", "submitted_at", "reviewed_at", "verification_status", "rejection_reason_code", "expiry_date")
        read_only_fields = ("id", "submitted_at", "reviewed_at", "verification_status", "rejection_reason_code")


class CreatorAgreementVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = CreatorAgreementVersion
        fields = ("id", "agreement_code", "title", "version", "language", "document_asset_reference", "content_hash", "effective_from", "effective_until", "status", "is_required", "created_at")


class CreatorAgreementAcceptanceSerializer(serializers.ModelSerializer):
    class Meta:
        model = CreatorAgreementAcceptance
        fields = ("id", "agreement_version", "accepted_at", "acceptance_source", "content_hash_snapshot", "correlation_id", "created_at")


class HistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = CreatorStatusHistory
        fields = ("id", "actor", "previous_status", "new_status", "reason_code", "reason", "correlation_id", "safe_metadata", "created_at")


class PublisherHistorySerializer(HistorySerializer):
    class Meta(HistorySerializer.Meta):
        model = PublisherStatusHistory


class PublisherProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = PublisherProfile
        fields = (
            "id", "publisher_code", "public_slug", "legal_business_name", "public_publisher_name",
            "publisher_type", "description", "country_code", "official_website_url", "public_contact_email",
            "public_contact_phone", "logo_asset_reference", "organization_reference", "operational_status",
            "verification_status", "application_status", "public_profile_status", "approved_at", "created_at", "updated_at",
        )
        read_only_fields = ("id", "publisher_code", "legal_business_name", "operational_status", "verification_status", "application_status", "approved_at", "created_at", "updated_at")


class PublicPublisherSerializer(serializers.ModelSerializer):
    verified = serializers.SerializerMethodField()

    class Meta:
        model = PublisherProfile
        fields = ("public_slug", "public_publisher_name", "publisher_type", "description", "country_code", "official_website_url", "public_contact_email", "public_contact_phone", "logo_asset_reference", "verified")

    def get_verified(self, obj) -> bool:
        return obj.verification_status == "verified" and obj.application_status == "approved" and obj.operational_status == "active"


class PublisherApplicationSerializer(serializers.ModelSerializer):
    class Meta:
        model = PublisherApplication
        fields = (
            "id", "application_reference", "application_version", "proposed_publisher_name", "proposed_legal_business_name",
            "publisher_type", "business_description", "country_code", "website_url", "application_data", "submitted_at",
            "status", "decision_at", "decision_reason_code", "decision_notes", "created_at", "updated_at",
        )
        read_only_fields = ("id", "application_reference", "application_version", "submitted_at", "status", "decision_at", "decision_reason_code", "decision_notes", "created_at", "updated_at")


class AdminPublisherApplicationSerializer(PublisherApplicationSerializer):
    applicant_user = serializers.UUIDField(source="applicant_user_id")
    assigned_reviewer = serializers.UUIDField(source="assigned_reviewer_id")
    decision_by = serializers.UUIDField(source="decision_by_id")
    submitted_snapshot = serializers.JSONField()

    class Meta(PublisherApplicationSerializer.Meta):
        fields = PublisherApplicationSerializer.Meta.fields + ("applicant_user", "assigned_reviewer", "decision_by", "submitted_snapshot")


class PublisherVerificationCaseSerializer(CreatorVerificationCaseSerializer):
    class Meta(CreatorVerificationCaseSerializer.Meta):
        model = PublisherVerificationCase


class PublisherEvidenceSerializer(CreatorEvidenceSerializer):
    class Meta(CreatorEvidenceSerializer.Meta):
        model = PublisherVerificationEvidence


class PublisherAgreementVersionSerializer(CreatorAgreementVersionSerializer):
    class Meta(CreatorAgreementVersionSerializer.Meta):
        model = PublisherAgreementVersion


class PublisherAgreementAcceptanceSerializer(CreatorAgreementAcceptanceSerializer):
    class Meta(CreatorAgreementAcceptanceSerializer.Meta):
        model = PublisherAgreementAcceptance


class PublisherMembershipSerializer(serializers.ModelSerializer):
    class Meta:
        model = PublisherMembership
        fields = ("id", "publisher", "user", "membership_type", "status", "invited_by", "invited_at", "invitation_expires_at", "accepted_at", "valid_from", "valid_until", "revoked_at", "created_at", "updated_at")
        read_only_fields = fields


class OnboardingEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = CreatorOnboardingEvent
        fields = ("id", "actor", "subject_user", "event_type", "target_type", "target_id", "previous_status", "new_status", "reason_code", "reason", "correlation_id", "safe_metadata", "created_at")

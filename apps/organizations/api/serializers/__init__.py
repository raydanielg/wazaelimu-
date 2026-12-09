from rest_framework import serializers

from apps.organizations.models import (
    Address,
    Branch,
    Institution,
    InstitutionApplication,
    InstitutionMembership,
    InstitutionVerificationCase,
    InstitutionVerificationEvidence,
    LegalEntity,
    LegalEntityVerificationCase,
    LegalEntityVerificationEvidence,
    Organization,
    OrganizationApplication,
    OrganizationAuditEvent,
    OrganizationCreatorAffiliation,
    OrganizationMembership,
    OrganizationPublisherLink,
    OrganizationVerificationCase,
    OrganizationVerificationEvidence,
)


class AddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = Address
        fields = (
            "id",
            "country_code",
            "region",
            "district",
            "city_or_town",
            "locality",
            "street_address",
            "postal_code",
            "latitude",
            "longitude",
            "address_type",
        )
        read_only_fields = ("id",)


class OrganizationSerializer(serializers.ModelSerializer):
    primary_address = AddressSerializer(required=False, allow_null=True)

    class Meta:
        model = Organization
        fields = (
            "id",
            "display_name",
            "organization_type",
            "description",
            "website_url",
            "logo_asset_reference",
            "country_code",
            "primary_address",
            "operational_status",
            "verification_status",
            "application_status",
            "public_visibility",
            "approved_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "operational_status",
            "verification_status",
            "application_status",
            "public_visibility",
            "approved_at",
            "created_at",
            "updated_at",
        )


class PublicOrganizationSerializer(serializers.ModelSerializer):
    verified = serializers.SerializerMethodField()

    class Meta:
        model = Organization
        fields = (
            "display_name",
            "organization_type",
            "description",
            "website_url",
            "logo_asset_reference",
            "country_code",
            "verified",
        )

    def get_verified(self, obj) -> bool:
        return (
            obj.verification_status == "verified"
            and obj.application_status == "approved"
            and obj.operational_status == "active"
        )


class OrganizationApplicationSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrganizationApplication
        fields = (
            "id",
            "application_reference",
            "application_version",
            "proposed_name",
            "proposed_type",
            "country_code",
            "description",
            "website_url",
            "initial_contact_reference",
            "application_data",
            "submitted_at",
            "status",
            "decision_at",
            "decision_reason_code",
            "decision_notes",
            "organization",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "application_reference",
            "application_version",
            "submitted_at",
            "status",
            "decision_at",
            "decision_reason_code",
            "decision_notes",
            "organization",
            "created_at",
            "updated_at",
        )


class AdminOrganizationApplicationSerializer(OrganizationApplicationSerializer):
    applicant_user = serializers.UUIDField(source="applicant_user_id")
    assigned_reviewer = serializers.UUIDField(source="assigned_reviewer_id")
    decision_by = serializers.UUIDField(source="decision_by_id")
    submitted_snapshot = serializers.JSONField()

    class Meta(OrganizationApplicationSerializer.Meta):
        fields = OrganizationApplicationSerializer.Meta.fields + (
            "applicant_user",
            "assigned_reviewer",
            "decision_by",
            "submitted_snapshot",
        )


class LegalEntitySerializer(serializers.ModelSerializer):
    registered_address = AddressSerializer(required=False, allow_null=True)
    registration_number = serializers.SerializerMethodField()
    tax_reference = serializers.SerializerMethodField()

    class Meta:
        model = LegalEntity
        fields = (
            "id",
            "organization",
            "legal_name",
            "legal_form",
            "registration_country_code",
            "registration_number",
            "tax_reference",
            "registered_address",
            "incorporation_date",
            "registration_authority_reference",
            "operational_status",
            "verification_status",
            "verified_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "organization",
            "operational_status",
            "verification_status",
            "verified_at",
            "created_at",
            "updated_at",
        )

    def _sensitive(self, obj):
        req = self.context.get("request")
        if not req or not getattr(req, "user", None):
            return False
        try:
            from apps.organizations.adapters.access_control.module_03_adapter import (
                Module03AccessControlAdapter,
            )

            return Module03AccessControlAdapter().has_scoped_permission(
                req.user,
                "legal_entities.view_sensitive_data",
                "organization",
                obj.organization_id,
                req,
            )
        except Exception:
            return False

    def get_registration_number(self, obj) -> str | None:
        return obj.get_registration_number() if self._sensitive(obj) else None

    def get_tax_reference(self, obj) -> str | None:
        return obj.get_tax_reference() if self._sensitive(obj) else None


class InstitutionSerializer(serializers.ModelSerializer):
    primary_address = AddressSerializer(required=False, allow_null=True)

    class Meta:
        model = Institution
        fields = (
            "id",
            "organization",
            "legal_entity",
            "name",
            "public_name",
            "institution_type",
            "description",
            "education_level_reference",
            "curriculum_reference",
            "country_code",
            "primary_address",
            "official_website",
            "public_contact_reference",
            "logo_asset_reference",
            "operational_status",
            "verification_status",
            "application_status",
            "public_visibility",
            "approved_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "organization",
            "operational_status",
            "verification_status",
            "application_status",
            "public_visibility",
            "approved_at",
            "created_at",
            "updated_at",
        )


class PublicInstitutionSerializer(serializers.ModelSerializer):
    verified = serializers.SerializerMethodField()

    class Meta:
        model = Institution
        fields = (
            "public_name",
            "institution_type",
            "description",
            "country_code",
            "official_website",
            "public_contact_reference",
            "logo_asset_reference",
            "verified",
        )

    def get_verified(self, obj) -> bool:
        return (
            obj.verification_status == "verified"
            and obj.application_status == "approved"
            and obj.operational_status == "active"
        )


class InstitutionApplicationSerializer(serializers.ModelSerializer):
    class Meta:
        model = InstitutionApplication
        fields = (
            "id",
            "application_reference",
            "version",
            "proposed_organization",
            "proposed_legal_entity",
            "proposed_institution_name",
            "institution_type",
            "country_code",
            "location_reference",
            "application_data",
            "submitted_at",
            "status",
            "reviewed_at",
            "decision_reason_code",
            "institution",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "application_reference",
            "version",
            "submitted_at",
            "status",
            "reviewed_at",
            "decision_reason_code",
            "institution",
            "created_at",
            "updated_at",
        )


class AdminInstitutionApplicationSerializer(InstitutionApplicationSerializer):
    applicant_user = serializers.UUIDField(source="applicant_user_id")
    decision_by = serializers.UUIDField(source="decision_by_id")
    submitted_snapshot = serializers.JSONField()

    class Meta(InstitutionApplicationSerializer.Meta):
        fields = InstitutionApplicationSerializer.Meta.fields + (
            "applicant_user",
            "decision_by",
            "submitted_snapshot",
        )


class BranchSerializer(serializers.ModelSerializer):
    address = AddressSerializer(required=False, allow_null=True)

    class Meta:
        model = Branch
        fields = (
            "id",
            "institution",
            "name",
            "branch_code",
            "branch_type",
            "description",
            "address",
            "contact_reference",
            "timezone_override",
            "operational_start_date",
            "operational_end_date",
            "status",
            "is_primary",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "institution", "status", "is_primary", "created_at", "updated_at")


class OrganizationMembershipSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrganizationMembership
        fields = (
            "id",
            "organization",
            "user",
            "membership_type",
            "status",
            "invited_by",
            "joined_at",
            "valid_from",
            "valid_until",
            "revoked_at",
            "invitation_reference",
            "membership_reason",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class InstitutionMembershipSerializer(serializers.ModelSerializer):
    class Meta:
        model = InstitutionMembership
        fields = (
            "id",
            "institution",
            "user",
            "membership_type",
            "status",
            "invited_by",
            "accepted_at",
            "valid_from",
            "valid_until",
            "revoked_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class OrganizationVerificationCaseSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrganizationVerificationCase
        fields = (
            "id",
            "case_reference",
            "verification_type",
            "status",
            "submitted_at",
            "started_at",
            "completed_at",
            "decision_reason_code",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class OrganizationEvidenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrganizationVerificationEvidence
        fields = (
            "id",
            "evidence_type",
            "media_asset_reference",
            "evidence_reference",
            "issuing_authority_reference",
            "submitted_at",
            "reviewed_at",
            "verification_status",
            "rejection_reason_code",
            "expiry_date",
            "safe_metadata",
        )
        read_only_fields = (
            "id",
            "submitted_at",
            "reviewed_at",
            "verification_status",
            "rejection_reason_code",
        )


class InstitutionVerificationCaseSerializer(OrganizationVerificationCaseSerializer):
    class Meta(OrganizationVerificationCaseSerializer.Meta):
        model = InstitutionVerificationCase


class InstitutionEvidenceSerializer(OrganizationEvidenceSerializer):
    class Meta(OrganizationEvidenceSerializer.Meta):
        model = InstitutionVerificationEvidence


class LegalEntityVerificationCaseSerializer(OrganizationVerificationCaseSerializer):
    class Meta(OrganizationVerificationCaseSerializer.Meta):
        model = LegalEntityVerificationCase


class LegalEntityEvidenceSerializer(OrganizationEvidenceSerializer):
    class Meta(OrganizationEvidenceSerializer.Meta):
        model = LegalEntityVerificationEvidence


class PublisherLinkSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrganizationPublisherLink
        fields = (
            "id",
            "organization",
            "publisher_profile",
            "relationship_type",
            "status",
            "valid_from",
            "valid_until",
            "approved_at",
            "revoked_at",
            "created_at",
        )
        read_only_fields = (
            "id",
            "organization",
            "status",
            "approved_at",
            "revoked_at",
            "created_at",
        )


class CreatorAffiliationSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrganizationCreatorAffiliation
        fields = (
            "id",
            "organization",
            "creator_profile",
            "affiliation_type",
            "status",
            "valid_from",
            "valid_until",
            "approved_at",
            "revoked_at",
            "created_at",
        )
        read_only_fields = (
            "id",
            "organization",
            "status",
            "approved_at",
            "revoked_at",
            "created_at",
        )


class OrganizationAuditEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrganizationAuditEvent
        fields = (
            "id",
            "action",
            "actor",
            "subject_user",
            "object_type",
            "object_id",
            "previous_state",
            "new_state",
            "reason_code",
            "correlation_id",
            "created_at",
        )
        read_only_fields = fields


class InstitutionHierarchySerializer(serializers.Serializer):
    institution = InstitutionSerializer()
    branches = BranchSerializer(many=True)


class OrganizationHierarchySerializer(serializers.Serializer):
    organization = OrganizationSerializer()
    legal_entities = LegalEntitySerializer(many=True)
    institutions = InstitutionHierarchySerializer(many=True)

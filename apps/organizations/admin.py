from django.contrib import admin

from .models import (
    Address,
    Branch,
    Institution,
    InstitutionApplication,
    InstitutionInvitation,
    InstitutionMembership,
    InstitutionOwnershipTransfer,
    InstitutionVerificationCase,
    LegalEntity,
    LegalEntityVerificationCase,
    Organization,
    OrganizationApplication,
    OrganizationAuditEvent,
    OrganizationCreatorAffiliation,
    OrganizationInvitation,
    OrganizationMembership,
    OrganizationOwnershipTransfer,
    OrganizationPublisherLink,
    OrganizationVerificationCase,
)


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    list_display = ("city_or_town", "region", "country_code", "address_type", "created_at")
    search_fields = ("city_or_town", "region", "postal_code", "country_code")
    list_filter = ("country_code", "address_type")


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = (
        "display_name",
        "organization_type",
        "country_code",
        "operational_status",
        "verification_status",
        "application_status",
        "created_at",
    )
    search_fields = ("display_name", "website_url")
    list_filter = (
        "operational_status",
        "verification_status",
        "application_status",
        "organization_type",
        "country_code",
    )
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(OrganizationApplication)
class OrganizationApplicationAdmin(admin.ModelAdmin):
    list_display = (
        "application_reference",
        "proposed_name",
        "applicant_user",
        "status",
        "submitted_at",
        "decision_at",
    )
    search_fields = ("application_reference", "proposed_name", "applicant_user__email")
    list_filter = ("status", "proposed_type", "country_code")
    readonly_fields = ("submitted_snapshot", "created_at", "updated_at")


@admin.register(LegalEntity)
class LegalEntityAdmin(admin.ModelAdmin):
    list_display = (
        "legal_name",
        "organization",
        "registration_country_code",
        "legal_form",
        "operational_status",
        "verification_status",
    )
    search_fields = ("legal_name", "organization__display_name")
    list_filter = (
        "operational_status",
        "verification_status",
        "registration_country_code",
        "legal_form",
    )
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(Institution)
class InstitutionAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "organization",
        "institution_type",
        "country_code",
        "operational_status",
        "verification_status",
        "application_status",
    )
    search_fields = ("name", "public_name", "organization__display_name")
    list_filter = (
        "operational_status",
        "verification_status",
        "application_status",
        "institution_type",
        "country_code",
    )
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(InstitutionApplication)
class InstitutionApplicationAdmin(admin.ModelAdmin):
    list_display = (
        "application_reference",
        "proposed_institution_name",
        "proposed_organization",
        "applicant_user",
        "status",
        "submitted_at",
    )
    search_fields = (
        "application_reference",
        "proposed_institution_name",
        "proposed_organization__display_name",
        "applicant_user__email",
    )
    list_filter = ("status", "institution_type", "country_code")
    readonly_fields = ("submitted_snapshot", "created_at", "updated_at")


@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = ("name", "branch_code", "institution", "branch_type", "status", "is_primary")
    search_fields = ("name", "branch_code", "institution__name")
    list_filter = ("status", "branch_type", "is_primary")


for model in (OrganizationMembership, InstitutionMembership):
    admin.site.register(
        model,
        type(
            "MembershipAdmin",
            (admin.ModelAdmin,),
            {
                "list_display": (
                    "user",
                    "membership_type",
                    "status",
                    "valid_from",
                    "valid_until",
                    "created_at",
                ),
                "list_filter": ("membership_type", "status"),
                "search_fields": ("user__email", "user__username"),
            },
        ),
    )
for model in (OrganizationInvitation, InstitutionInvitation):
    admin.site.register(
        model,
        type(
            "InvitationAdmin",
            (admin.ModelAdmin,),
            {
                "list_display": (
                    "invited_user",
                    "proposed_membership_type",
                    "status",
                    "expires_at",
                    "accepted_at",
                ),
                "list_filter": ("status", "proposed_membership_type"),
                "search_fields": ("invited_user__email",),
            },
        ),
    )
for model in (OrganizationOwnershipTransfer, InstitutionOwnershipTransfer):
    admin.site.register(
        model,
        type(
            "OwnershipTransferAdmin",
            (admin.ModelAdmin,),
            {
                "list_display": (
                    "current_owner_membership",
                    "target_membership",
                    "status",
                    "created_at",
                    "expires_at",
                    "accepted_at",
                ),
                "list_filter": ("status",),
            },
        ),
    )
for model in (
    OrganizationVerificationCase,
    InstitutionVerificationCase,
    LegalEntityVerificationCase,
):
    admin.site.register(
        model,
        type(
            "VerificationCaseAdmin",
            (admin.ModelAdmin,),
            {
                "list_display": (
                    "case_reference",
                    "verification_type",
                    "status",
                    "submitted_at",
                    "completed_at",
                ),
                "list_filter": ("status", "verification_type"),
            },
        ),
    )
admin.site.register(OrganizationPublisherLink)
admin.site.register(OrganizationCreatorAffiliation)


@admin.register(OrganizationAuditEvent)
class OrganizationAuditEventAdmin(admin.ModelAdmin):
    list_display = (
        "action",
        "organization",
        "institution",
        "actor",
        "subject_user",
        "correlation_id",
        "created_at",
    )
    search_fields = ("action", "correlation_id", "actor__email", "subject_user__email")
    list_filter = ("action", "object_type")
    readonly_fields = [field.name for field in OrganizationAuditEvent._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

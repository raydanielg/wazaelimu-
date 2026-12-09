ORGANIZATION_TYPES = (
    ("education_group", "Education group"),
    ("school_network", "School network"),
    ("university_group", "University group"),
    ("publishing_group", "Publishing group"),
    ("training_organization", "Training organization"),
    ("educational_nonprofit", "Educational non-profit"),
    ("education_service_provider", "Education service provider"),
    ("other_approved_type", "Other approved type"),
)

INSTITUTION_TYPES = (
    ("preschool", "Preschool"),
    ("primary_school", "Primary school"),
    ("secondary_school", "Secondary school"),
    ("college", "College"),
    ("university", "University"),
    ("vocational_training_center", "Vocational training centre"),
    ("tutoring_center", "Tutoring centre"),
    ("educational_training_center", "Educational training centre"),
    ("other_approved_institution", "Other approved institution"),
)

LEGAL_FORMS = (
    ("registered_company", "Registered company"),
    ("registered_institution", "Registered institution"),
    ("nonprofit_organization", "Non-profit organization"),
    ("government_entity", "Government entity"),
    ("trust", "Trust"),
    ("partnership", "Partnership"),
    ("other_configured_legal_form", "Other configured legal form"),
)

APPLICATION_STATUSES = (
    ("draft", "Draft"),
    ("submitted", "Submitted"),
    ("pending_review", "Pending review"),
    ("in_review", "In review"),
    ("changes_requested", "Changes requested"),
    ("approved", "Approved"),
    ("rejected", "Rejected"),
    ("withdrawn", "Withdrawn"),
    ("closed", "Closed"),
)
ACTIVE_APPLICATION_STATUSES = (
    "draft",
    "submitted",
    "pending_review",
    "in_review",
    "changes_requested",
)

ORGANIZATION_OPERATIONAL_STATUSES = (
    ("draft", "Draft"),
    ("pending_review", "Pending review"),
    ("active", "Active"),
    ("restricted", "Restricted"),
    ("suspended", "Suspended"),
    ("deactivated", "Deactivated"),
    ("closed", "Closed"),
)
LEGAL_ENTITY_OPERATIONAL_STATUSES = (
    ("draft", "Draft"),
    ("pending_verification", "Pending verification"),
    ("verified", "Verified"),
    ("changes_requested", "Changes requested"),
    ("rejected", "Rejected"),
    ("expired", "Expired"),
    ("suspended", "Suspended"),
    ("inactive", "Inactive"),
)
INSTITUTION_OPERATIONAL_STATUSES = ORGANIZATION_OPERATIONAL_STATUSES
BRANCH_STATUSES = (
    ("draft", "Draft"),
    ("active", "Active"),
    ("suspended", "Suspended"),
    ("inactive", "Inactive"),
    ("closed", "Closed"),
)
VERIFICATION_STATUSES = (
    ("not_started", "Not started"),
    ("pending", "Pending"),
    ("in_review", "In review"),
    ("changes_requested", "Changes requested"),
    ("verified", "Verified"),
    ("rejected", "Rejected"),
    ("expired", "Expired"),
    ("revoked", "Revoked"),
)
PUBLIC_VISIBILITY = (("hidden", "Hidden"), ("public", "Public"), ("limited", "Limited"))
ADDRESS_TYPES = (
    ("registered", "Registered"),
    ("primary", "Primary"),
    ("campus", "Campus"),
    ("mailing", "Mailing"),
    ("operational", "Operational"),
)
BRANCH_TYPES = (
    ("main_campus", "Main campus"),
    ("campus", "Campus"),
    ("regional_branch", "Regional branch"),
    ("satellite_branch", "Satellite branch"),
    ("administrative_office", "Administrative office"),
)
ORGANIZATION_MEMBERSHIP_TYPES = (
    ("owner", "Owner"),
    ("organization_admin", "Organization administrator"),
    ("manager", "Manager"),
    ("authorized_representative", "Authorized representative"),
    ("staff", "Staff"),
    ("contributor", "Contributor"),
    ("observer", "Observer"),
)
INSTITUTION_MEMBERSHIP_TYPES = (
    ("institution_owner", "Institution owner"),
    ("institution_admin", "Institution administrator"),
    ("principal_or_head", "Principal or head"),
    ("academic_administrator", "Academic administrator"),
    ("teacher_or_educator", "Teacher or educator"),
    ("support_staff", "Support staff"),
    ("administrative_staff", "Administrative staff"),
    ("authorized_representative", "Authorized representative"),
    ("observer", "Observer"),
)
MEMBERSHIP_STATUSES = (
    ("pending_invitation", "Pending invitation"),
    ("pending_acceptance", "Pending acceptance"),
    ("active", "Active"),
    ("suspended", "Suspended"),
    ("expired", "Expired"),
    ("revoked", "Revoked"),
    ("rejected", "Rejected"),
)
LIVE_MEMBERSHIP_STATUSES = ("pending_invitation", "pending_acceptance", "active", "suspended")
INVITATION_STATUSES = (
    ("pending", "Pending"),
    ("accepted", "Accepted"),
    ("revoked", "Revoked"),
    ("expired", "Expired"),
    ("cancelled", "Cancelled"),
)
VERIFICATION_TYPES = (
    ("organizational_identity", "Organizational identity"),
    ("authorized_representative", "Authorized representative"),
    ("business_operation", "Business operation"),
    ("legal_identity", "Legal identity"),
    ("ownership_authority", "Ownership or authority"),
    ("institution_existence", "Institution existence"),
    ("institution_identity", "Institution identity"),
    ("operating_authority", "Operating authority"),
    ("legal_entity_association", "Legal entity association"),
    ("educational_classification", "Educational classification"),
    ("location_verification", "Location verification"),
    ("other_configured", "Other configured verification"),
)
EVIDENCE_TYPES = VERIFICATION_TYPES
PUBLISHER_RELATIONSHIP_TYPES = (
    ("owned_by", "Owned by"),
    ("operated_by", "Operated by"),
    ("affiliated_with", "Affiliated with"),
    ("publishing_partner", "Publishing partner"),
    ("authorized_publisher", "Authorized publisher"),
    ("other_approved_relationship", "Other approved relationship"),
)
CREATOR_AFFILIATION_TYPES = (
    ("employed_by", "Employed by"),
    ("contracted_by", "Contracted by"),
    ("affiliated_with", "Affiliated with"),
    ("authorized_contributor", "Authorized contributor"),
    ("educational_partner", "Educational partner"),
)
RELATIONSHIP_STATUSES = (
    ("pending", "Pending"),
    ("active", "Active"),
    ("suspended", "Suspended"),
    ("revoked", "Revoked"),
    ("expired", "Expired"),
)
TRANSFER_STATUSES = (
    ("pending_acceptance", "Pending acceptance"),
    ("accepted", "Accepted"),
    ("cancelled", "Cancelled"),
    ("expired", "Expired"),
)

ORGANIZATION_PERMISSIONS = (
    "organizations.view_own",
    "organizations.create",
    "organizations.update_own",
    "organizations.view_public",
    "organizations.manage_members",
    "organizations.manage_legal_entities",
    "organizations.manage_institutions",
    "organizations.manage_relationships",
    "organizations.manage_branches",
    "organizations.manage_ownership",
    "organizations.review",
    "organizations.approve",
    "organizations.reject",
    "organizations.suspend",
    "organizations.restore",
)
INSTITUTION_PERMISSIONS = (
    "institutions.view_own",
    "institutions.create",
    "institutions.update_own",
    "institutions.view_public",
    "institutions.manage_members",
    "institutions.manage_branches",
    "institutions.manage_verification",
    "institutions.view_history",
    "institutions.review",
    "institutions.approve",
    "institutions.reject",
    "institutions.suspend",
    "institutions.restore",
)
BRANCH_PERMISSIONS = (
    "branches.view",
    "branches.create",
    "branches.update",
    "branches.activate",
    "branches.deactivate",
    "branches.manage_address",
)
LEGAL_ENTITY_PERMISSIONS = (
    "legal_entities.view",
    "legal_entities.create",
    "legal_entities.update",
    "legal_entities.verify",
    "legal_entities.view_sensitive_data",
)
ORGANIZATION_MEMBER_PERMISSIONS = (
    "organizations.members.view",
    "organizations.members.invite",
    "organizations.members.manage",
    "organizations.members.revoke",
)
INSTITUTION_MEMBER_PERMISSIONS = (
    "institutions.members.view",
    "institutions.members.invite",
    "institutions.members.manage",
    "institutions.members.revoke",
)
RELATIONSHIP_PERMISSIONS = (
    "organizations.publishers.view",
    "organizations.publishers.link",
    "organizations.publishers.unlink",
    "organizations.creators.view",
    "organizations.creators.affiliate",
    "organizations.creators.revoke_affiliation",
)
ADMIN_PERMISSIONS = (
    "organizations.admin.view",
    "organizations.admin.manage",
    "organizations.admin.review",
    "institutions.admin.view",
    "institutions.admin.manage",
    "institutions.admin.review",
)
MODULE_PERMISSIONS = (
    ORGANIZATION_PERMISSIONS
    + INSTITUTION_PERMISSIONS
    + BRANCH_PERMISSIONS
    + LEGAL_ENTITY_PERMISSIONS
    + ORGANIZATION_MEMBER_PERMISSIONS
    + INSTITUTION_MEMBER_PERMISSIONS
    + RELATIONSHIP_PERMISSIONS
    + ADMIN_PERMISSIONS
)

ORGANIZATION_ROLE_BY_MEMBERSHIP = {
    "owner": "organization_owner",
    "organization_admin": "organization_admin",
    "manager": "organization_manager",
    "authorized_representative": "organization_representative",
    "staff": "organization_staff",
    "contributor": "organization_contributor",
    "observer": "organization_observer",
}
INSTITUTION_ROLE_BY_MEMBERSHIP = {
    "institution_owner": "institution_owner",
    "institution_admin": "institution_admin",
    "principal_or_head": "institution_head",
    "academic_administrator": "institution_academic_administrator",
    "teacher_or_educator": "institution_educator",
    "support_staff": "institution_support_staff",
    "administrative_staff": "institution_administrative_staff",
    "authorized_representative": "institution_representative",
    "observer": "institution_observer",
}

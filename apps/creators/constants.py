CREATOR_TYPES = (
    ("teacher", "Teacher"), ("author", "Author"), ("independent_creator", "Independent creator"),
    ("educational_content_creator", "Educational content creator"), ("tutor", "Tutor"),
    ("subject_specialist", "Subject specialist"), ("other_configured_type", "Other configured type"),
)
PUBLISHER_TYPES = (
    ("educational_publisher", "Educational publisher"), ("textbook_publisher", "Textbook publisher"),
    ("academic_publisher", "Academic publisher"), ("independent_publishing_house", "Independent publishing house"),
    ("digital_content_publisher", "Digital content publisher"), ("institutional_publisher", "Institutional publisher"),
    ("other_approved_type", "Other approved type"),
)
APPLICATION_STATUSES = (
    ("draft", "Draft"), ("submitted", "Submitted"), ("pending_review", "Pending review"),
    ("in_review", "In review"), ("changes_requested", "Changes requested"), ("approved", "Approved"),
    ("rejected", "Rejected"), ("withdrawn", "Withdrawn"), ("closed", "Closed"),
)
ACTIVE_APPLICATION_STATUSES = ("draft", "submitted", "pending_review", "in_review", "changes_requested")
VERIFICATION_STATUSES = (
    ("not_started", "Not started"), ("pending", "Pending"), ("in_review", "In review"),
    ("changes_requested", "Changes requested"), ("verified", "Verified"), ("rejected", "Rejected"),
    ("expired", "Expired"), ("revoked", "Revoked"),
)
OPERATIONAL_STATUSES = (
    ("onboarding", "Onboarding"), ("active", "Active"), ("restricted", "Restricted"),
    ("suspended", "Suspended"), ("deactivated", "Deactivated"), ("closed", "Closed"),
)
PUBLIC_STATUSES = (("hidden", "Hidden"), ("public", "Public"), ("limited", "Limited"))
MEMBERSHIP_TYPES = (
    ("owner", "Owner"), ("manager", "Manager"), ("editor", "Editor"),
    ("contributor", "Contributor"), ("authorized_representative", "Authorized representative"),
)
MEMBERSHIP_STATUSES = (
    ("pending", "Pending"), ("active", "Active"), ("suspended", "Suspended"),
    ("revoked", "Revoked"), ("expired", "Expired"), ("declined", "Declined"),
)
EVIDENCE_TYPES = (
    ("identity", "Identity"), ("professional_credential", "Professional credential"),
    ("educational_qualification", "Educational qualification"), ("business_identity", "Business identity"),
    ("business_registration", "Business registration"), ("authorized_representative", "Authorized representative"),
    ("publishing_authority", "Publishing authority"), ("distribution_rights", "Distribution rights"),
    ("other_configured", "Other configured evidence"),
)
LANGUAGES = (("en", "English"), ("sw", "Swahili"))

CREATOR_PERMISSIONS = (
    "creators.profile.view_own", "creators.profile.update_own", "creators.profile.view_public",
    "creators.application.create", "creators.application.update_draft", "creators.application.submit",
    "creators.application.withdraw", "creators.application.view_own", "creators.verification.submit",
    "creators.verification.view_own", "creators.verification.evidence.submit", "creators.verification.review",
    "creators.verification.approve", "creators.verification.reject", "creators.profile.suspend",
    "creators.profile.restore",
)
PUBLISHER_PERMISSIONS = (
    "publishers.profile.create", "publishers.profile.view_own", "publishers.profile.update_own",
    "publishers.application.submit", "publishers.application.view_own", "publishers.verification.submit",
    "publishers.verification.review", "publishers.verification.approve", "publishers.verification.reject",
    "publishers.members.view",
    "publishers.members.invite", "publishers.members.manage", "publishers.members.revoke",
    "publishers.ownership.transfer", "publishers.profile.suspend", "publishers.profile.restore",
)
MODULE_PERMISSIONS = CREATOR_PERMISSIONS + PUBLISHER_PERMISSIONS

DEFAULT_APPLICATION_DATA_KEYS = {
    "motivation", "content_focus", "target_audience", "language", "experience", "sample_references",
    "rights_declaration", "policy_acceptance",
}

SCOPE_TYPES = (
    ("global", "Global"),
    ("self", "Self"),
    ("organization", "Organization"),
    ("legal_entity", "Legal entity"),
    ("institution", "Institution"),
    ("branch", "Branch"),
    ("department", "Department"),
    ("resource", "Resource"),
    ("publisher", "Publisher"),
    ("assigned_queue", "Assigned queue"),
)
ROLE_TYPES = (("system", "System"), ("custom", "Custom"))
ASSIGNMENT_STATUSES = (
    ("pending", "Pending"), ("active", "Active"), ("suspended", "Suspended"),
    ("expired", "Expired"), ("revoked", "Revoked"), ("rejected", "Rejected"),
)
APPROVAL_DECISIONS = (
    ("pending", "Pending"), ("approved", "Approved"), ("rejected", "Rejected"), ("cancelled", "Cancelled"),
)
ACTIONS = (
    "view", "list", "create", "update", "delete", "approve", "reject", "publish", "suspend", "cancel", "track",
    "restore", "assign", "revoke", "export", "manage", "configure", "reconcile", "refund", "audit",
    "retry",
)
SYSTEM_ROLE_CODES = (
    "student_customer", "creator", "reviewer_moderator", "finance_officer", "administrator", "super_administrator",
)
PRIVILEGED_ROLE_CODES = {"administrator", "super_administrator", "finance_officer", "reviewer_moderator"}
GLOBAL_SCOPE_ID = "00000000-0000-0000-0000-000000000000"

SETTING_DATA_TYPE_STRING = "string"
SETTING_DATA_TYPE_INTEGER = "integer"
SETTING_DATA_TYPE_DECIMAL = "decimal"
SETTING_DATA_TYPE_BOOLEAN = "boolean"
SETTING_DATA_TYPE_JSON = "json"
SETTING_DATA_TYPE_URL = "url"
SETTING_DATA_TYPE_EMAIL = "email"
SETTING_DATA_TYPE_DATE = "date"
SETTING_DATA_TYPE_DATETIME = "datetime"
SETTING_DATA_TYPE_ENUM = "enum"

SETTING_DATA_TYPES = (
    (SETTING_DATA_TYPE_STRING, "String"),
    (SETTING_DATA_TYPE_INTEGER, "Integer"),
    (SETTING_DATA_TYPE_DECIMAL, "Decimal"),
    (SETTING_DATA_TYPE_BOOLEAN, "Boolean"),
    (SETTING_DATA_TYPE_JSON, "JSON"),
    (SETTING_DATA_TYPE_URL, "URL"),
    (SETTING_DATA_TYPE_EMAIL, "Email"),
    (SETTING_DATA_TYPE_DATE, "Date"),
    (SETTING_DATA_TYPE_DATETIME, "Datetime"),
    (SETTING_DATA_TYPE_ENUM, "Enum"),
)

ENVIRONMENT_ALL = "all"
ENVIRONMENT_CHOICES = (
    (ENVIRONMENT_ALL, "All environments"),
    ("development", "Development"),
    ("testing", "Testing"),
    ("staging", "Staging"),
    ("production", "Production"),
)

MODULE_GROUP_CORE = "core_foundation"
MODULE_GROUP_IDENTITY = "identity_access"
MODULE_GROUPS = (
    (MODULE_GROUP_CORE, "Core & Foundation"),
    (MODULE_GROUP_IDENTITY, "Identity & Access"),
    ("education", "Education"),
    ("content", "Content"),
    ("marketplace", "Marketplace"),
    ("commerce", "Commerce"),
    ("payments", "Payments"),
    ("finance", "Finance"),
    ("learning", "Learning"),
    ("media", "Media"),
    ("analytics", "Analytics"),
    ("administration", "Administration"),
    ("operations", "Operations"),
)

MODULE_INSTALLATION_RESERVED = "reserved"
MODULE_INSTALLATION_INSTALLED = "installed"
MODULE_INSTALLATION_STATUSES = (
    (MODULE_INSTALLATION_RESERVED, "Reserved"),
    (MODULE_INSTALLATION_INSTALLED, "Installed"),
    ("missing", "Missing"),
)

MODULE_OPERATIONAL_OPERATIONAL = "operational"
MODULE_OPERATIONAL_NOT_INSTALLED = "not_installed"
MODULE_OPERATIONAL_STATUSES = (
    (MODULE_OPERATIONAL_OPERATIONAL, "Operational"),
    ("degraded", "Degraded"),
    ("disabled", "Disabled"),
    (MODULE_OPERATIONAL_NOT_INSTALLED, "Not installed"),
)

MODULE_INITIALIZATION_STATUSES = (
    ("pending", "Pending"),
    ("initialized", "Initialized"),
    ("failed", "Failed"),
    ("not_required", "Not required"),
)

POLICY_TYPE_CHOICES = (
    ("registration", "Registration policy"),
    ("creator_onboarding", "Creator onboarding policy"),
    ("business_onboarding", "Business onboarding policy"),
    ("content_publication", "Content publication policy reference"),
    ("file_upload", "File upload default policy reference"),
    ("platform_availability", "Default platform availability policy"),
    ("operational_restriction", "General operational restrictions"),
    ("account_eligibility", "Account eligibility policy reference"),
    ("maintenance_access", "Maintenance access policy"),
)

MAINTENANCE_TYPE_CHOICES = (
    ("global", "Global maintenance"),
    ("scheduled", "Scheduled maintenance"),
    ("emergency", "Emergency maintenance"),
)

MAINTENANCE_STATUS_CHOICES = (
    ("scheduled", "Scheduled"),
    ("active", "Active"),
    ("completed", "Completed"),
    ("cancelled", "Cancelled"),
    ("expired", "Expired"),
)

CORE_PERMISSIONS = (
    "view_public_configuration",
    "view_private_configuration",
    "create_configuration",
    "update_configuration",
    "delete_configuration",
    "view_configuration_history",
    "rollback_configuration",
    "manage_feature_flags",
    "evaluate_feature_flags",
    "view_module_registry",
    "manage_module_registry",
    "manage_platform_policies",
    "schedule_maintenance",
    "activate_maintenance",
    "deactivate_maintenance",
    "view_operational_health",
    "view_configuration_audit",
)

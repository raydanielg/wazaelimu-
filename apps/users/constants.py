VISIBILITIES = (("private", "Private"), ("limited", "Limited"), ("public", "Public"))
LANGUAGES = ("en", "sw")
DATE_FORMATS = ("iso", "dd/mm/yyyy", "mm/dd/yyyy")
TIME_FORMATS = ("24h", "12h")
CHANNELS = ("in_app", "push", "email", "sms")
RESOURCE_FORMATS = (
    "ebook",
    "book",
    "video",
    "series",
    "practical",
    "notes",
    "past_paper",
    "tutorial",
)
NOTIFICATIONS = {
    "security.alert": {"mandatory": True},
    "account.activity": {"mandatory": True},
    "purchase.update": {},
    "order.update": {},
    "creator.activity": {},
    "learning.reminder": {},
    "product.update": {},
    "marketing.communication": {},
}
PROFILE_PERMISSIONS = [
    "users.profile.view_own",
    "users.profile.update_own",
    "users.profile.view_public",
    "users.profile.manage_public_visibility",
    "users.profile.manage_customer_profile",
    "users.profile.manage_preferences",
    "users.profile.manage_notification_preferences",
    "users.profile.manage_privacy",
    "users.profile.manage_avatar",
    "users.admin.view_profiles",
    "users.admin.update_profiles",
    "users.admin.view_profile_history",
    "users.admin.manage_profile_restrictions",
]

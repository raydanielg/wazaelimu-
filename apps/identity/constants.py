ACCOUNT_STATUSES = (
    ("pending_verification", "Pending verification"),
    ("active", "Active"),
    ("temporarily_locked", "Temporarily locked"),
    ("suspended", "Suspended"),
    ("deactivated", "Deactivated"),
    ("closed", "Closed"),
)
OTP_PURPOSES = (
    ("email_verification", "Email verification"),
    ("phone_verification", "Phone verification"),
    ("password_reset", "Password reset"),
    ("email_change", "Email change"),
    ("phone_change", "Phone change"),
    ("login_verification", "Login verification"),
)
SESSION_STATUSES = (("active", "Active"), ("revoked", "Revoked"), ("expired", "Expired"))
SECURITY_EVENT_TYPES = (
    ("registration_started", "Registration started"),
    ("registration_completed", "Registration completed"),
    ("contact_verified", "Contact verified"),
    ("login_success", "Login success"),
    ("login_failed", "Login failed"),
    ("logout", "Logout"),
    ("session_revoked", "Session revoked"),
    ("password_changed", "Password changed"),
    ("password_reset_requested", "Password reset requested"),
    ("password_reset_completed", "Password reset completed"),
    ("otp_sent", "OTP sent"),
    ("otp_failed", "OTP failed"),
    ("mfa_enabled", "MFA enabled"),
    ("mfa_disabled", "MFA disabled"),
    ("mfa_failed", "MFA failed"),
    ("suspicious_login", "Suspicious login"),
    ("account_locked", "Account locked"),
    ("account_unlocked", "Account unlocked"),
    ("contact_changed", "Contact changed"),
    ("recovery_code_used", "Recovery code used"),
)

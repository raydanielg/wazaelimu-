# Module 04 User Profile Architecture

Central profile module using identity.User, Module 03 authorization and Module 01 responses. Models: UserProfile, CustomerProfile, UserPreference, NotificationPreference, ProfilePrivacySetting, ProfileAuditEvent. Identity/authentication/authorization/media/notification delivery remain external. Profile initialization is transactional and idempotent.

# Module 04 Data Model

UUID keys. One-to-one UserProfile, CustomerProfile, UserPreference and ProfilePrivacySetting to AUTH_USER_MODEL. NotificationPreference unique user+code+channel. Audit events store actor, subject, event type, changed field names and safe metadata only. Migration users.0001_initial applied.

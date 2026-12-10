# RBAC

Payment permission codes are registered in Module 03. Customer methods/attempts use `payments.methods.read`, `payments.attempts.create_own`, `payments.attempts.read_own`, and `payments.attempts.refresh_own`. Sensitive admin/refund/reconciliation permissions are catalogued with MFA/recent-auth requirements where appropriate. Internal Commerce initiation uses a dedicated service token, not customer RBAC.

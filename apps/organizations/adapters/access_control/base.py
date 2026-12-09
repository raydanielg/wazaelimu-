class AccessControlAdapter:
    def has_scoped_permission(self, user, permission, scope_type, scope_id, context=None):
        raise NotImplementedError

    def assign_scoped_role(
        self, user, role_code, scope_type, scope_id, reason="", system_source="module06"
    ):
        raise NotImplementedError

    def revoke_assignment(self, assignment_id, reason="", system_source="module06"):
        raise NotImplementedError

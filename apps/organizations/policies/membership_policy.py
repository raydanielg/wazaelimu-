class MembershipPolicy:
    def configuration(self):
        return {
            "allow_multiple_organizations_per_user": True,
            "allow_multiple_institutions_per_user": True,
            "temporary_memberships_enabled": True,
        }

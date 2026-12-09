from apps.organizations.exceptions import OrganizationConflictError


class StatusTransitionService:
    ORGANIZATION_TRANSITIONS = {
        "draft": {"pending_review", "closed"},
        "pending_review": {"active", "restricted", "suspended", "closed"},
        "active": {"restricted", "suspended", "deactivated", "closed"},
        "restricted": {"active", "suspended", "deactivated", "closed"},
        "suspended": {"active", "restricted", "deactivated", "closed"},
        "deactivated": {"closed"},
        "closed": set(),
    }
    INSTITUTION_TRANSITIONS = ORGANIZATION_TRANSITIONS
    BRANCH_TRANSITIONS = {
        "draft": {"active", "inactive", "closed"},
        "active": {"suspended", "inactive", "closed"},
        "suspended": {"active", "inactive", "closed"},
        "inactive": {"active", "closed"},
        "closed": set(),
    }
    MEMBERSHIP_TRANSITIONS = {
        "pending_invitation": {"pending_acceptance", "active", "revoked", "expired", "rejected"},
        "pending_acceptance": {"active", "revoked", "expired", "rejected"},
        "active": {"suspended", "expired", "revoked"},
        "suspended": {"active", "expired", "revoked"},
        "expired": set(),
        "revoked": set(),
        "rejected": set(),
    }

    def validate(self, kind, current, target):
        transitions = {
            "organization": self.ORGANIZATION_TRANSITIONS,
            "institution": self.INSTITUTION_TRANSITIONS,
            "branch": self.BRANCH_TRANSITIONS,
            "membership": self.MEMBERSHIP_TRANSITIONS,
        }[kind]
        if target not in transitions.get(current, set()):
            raise OrganizationConflictError(
                f"Invalid {kind} status transition.",
                details={"current_status": current, "target_status": target},
            )

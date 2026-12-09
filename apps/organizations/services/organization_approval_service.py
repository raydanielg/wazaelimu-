from apps.organizations.services.organization_application_service import (
    OrganizationApplicationService,
)


class OrganizationApprovalService(OrganizationApplicationService):
    """Named approval facade retained for cross-module architecture clarity."""

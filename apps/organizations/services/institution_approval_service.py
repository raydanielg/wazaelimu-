from apps.organizations.services.institution_application_service import (
    InstitutionApplicationService,
)


class InstitutionApprovalService(InstitutionApplicationService):
    """Named approval facade retained for cross-module architecture clarity."""

from apps.organizations.services.institution_membership_service import InstitutionMembershipService
from apps.organizations.services.organization_membership_service import (
    OrganizationMembershipService,
)


class OwnershipService:
    """Facade for explicit ownership-transfer workflows.

    Generic PATCH endpoints never call this service. Ownership changes are only
    initiated and accepted through tokenized service workflows.
    """

    organization = OrganizationMembershipService
    institution = InstitutionMembershipService

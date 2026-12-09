from apps.organizations.models import InstitutionMembership, OrganizationMembership


def organization_members(organization):
    return OrganizationMembership.objects.filter(organization=organization).select_related(
        "user", "invited_by"
    )


def institution_members(institution):
    return InstitutionMembership.objects.filter(institution=institution).select_related(
        "user", "invited_by"
    )

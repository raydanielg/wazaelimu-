from apps.organizations.models import InstitutionVerificationCase, OrganizationVerificationCase


def organization_cases(organization):
    return OrganizationVerificationCase.objects.filter(organization=organization).prefetch_related(
        "evidence"
    )


def institution_cases(institution):
    return InstitutionVerificationCase.objects.filter(institution=institution).prefetch_related(
        "evidence"
    )

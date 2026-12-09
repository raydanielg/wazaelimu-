from apps.organizations.models import LegalEntity


def legal_entities_for_organization(organization):
    return LegalEntity.objects.filter(organization=organization).select_related(
        "registered_address"
    )

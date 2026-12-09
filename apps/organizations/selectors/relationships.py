from apps.organizations.models import OrganizationCreatorAffiliation, OrganizationPublisherLink


def publisher_links(organization):
    return OrganizationPublisherLink.objects.filter(organization=organization).select_related(
        "publisher_profile"
    )


def creator_affiliations(organization):
    return OrganizationCreatorAffiliation.objects.filter(organization=organization).select_related(
        "creator_profile"
    )

from apps.organizations.models import Branch


def branches_for_institution(institution):
    return Branch.objects.filter(institution=institution).select_related("address", "institution")

from apps.organizations.models import Institution, InstitutionApplication


def institutions_visible_to_user(user):
    if not user or not user.is_authenticated:
        return Institution.objects.none()
    return (
        Institution.objects.filter(memberships__user=user, memberships__status="active")
        .select_related("organization", "legal_entity", "primary_address")
        .distinct()
    )


def my_institutions(user):
    return institutions_visible_to_user(user)


def institution_applications_for_user(user):
    return InstitutionApplication.objects.filter(applicant_user=user).order_by("-created_at")

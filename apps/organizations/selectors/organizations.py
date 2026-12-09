from apps.organizations.models import Organization, OrganizationApplication


def organizations_visible_to_user(user):
    qs = Organization.objects.all().select_related("primary_address")
    if not user or not user.is_authenticated:
        return qs.none()
    return qs.filter(memberships__user=user, memberships__status="active").distinct()


def my_organizations(user):
    return organizations_visible_to_user(user)


def organization_applications_for_user(user):
    return OrganizationApplication.objects.filter(applicant_user=user).order_by("-created_at")

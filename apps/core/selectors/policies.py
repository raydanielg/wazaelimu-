from apps.core.models import PlatformPolicy


def policies_queryset():
    return PlatformPolicy.objects.all()

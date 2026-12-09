from apps.core.models import ModuleRegistry


def modules_queryset():
    return ModuleRegistry.objects.prefetch_related("dependencies__depends_on")

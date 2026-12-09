from apps.core.models import MaintenanceWindow


def maintenance_queryset():
    return MaintenanceWindow.objects.select_related("created_by", "activated_by", "deactivated_by")

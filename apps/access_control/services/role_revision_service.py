from apps.access_control.models import RoleRevision


class RoleRevisionService:
    def history_for_role(self, role):
        return RoleRevision.objects.filter(role=role).order_by("-created_at")

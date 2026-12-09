from django.apps import AppConfig


class OrganizationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.organizations"
    label = "organizations"
    verbose_name = "Organization & Institution Management"

    def ready(self):
        from apps.access_control.services.scope_service import ScopeService

        def organization_exists(scope_id):
            from apps.organizations.models import Organization

            return (
                Organization.objects.filter(id=scope_id)
                .exclude(operational_status="closed")
                .exists()
            )

        def legal_entity_exists(scope_id):
            from apps.organizations.models import LegalEntity

            return (
                LegalEntity.objects.filter(id=scope_id)
                .exclude(operational_status="inactive")
                .exists()
            )

        def institution_exists(scope_id):
            from apps.organizations.models import Institution

            return (
                Institution.objects.filter(id=scope_id)
                .exclude(operational_status="closed")
                .exists()
            )

        def branch_exists(scope_id):
            from apps.organizations.models import Branch

            return Branch.objects.filter(id=scope_id).exclude(status="closed").exists()

        service = ScopeService()
        service.register_scope_resolver("organization", organization_exists)
        service.register_scope_resolver("legal_entity", legal_entity_exists)
        service.register_scope_resolver("institution", institution_exists)
        service.register_scope_resolver("branch", branch_exists)

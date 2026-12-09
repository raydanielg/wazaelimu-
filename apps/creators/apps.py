from django.apps import AppConfig


class CreatorsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.creators"

    def ready(self):
        from apps.access_control.services.scope_service import ScopeService

        def publisher_exists(scope_id):
            from apps.creators.models import PublisherProfile
            return PublisherProfile.objects.filter(id=scope_id).exclude(operational_status="closed").exists()

        ScopeService().register_scope_resolver("publisher", publisher_exists)

import django_filters

from apps.core.models import (
    ConfigurationAuditEvent,
    FeatureFlag,
    MaintenanceWindow,
    ModuleRegistry,
    PlatformPolicy,
    PlatformSetting,
    SettingCategory,
)


class SettingFilter(django_filters.FilterSet):
    class Meta:
        model = PlatformSetting
        fields = {
            "key": ("exact", "icontains"),
            "category__slug": ("exact",),
            "data_type": ("exact",),
            "is_public": ("exact",),
            "is_sensitive": ("exact",),
            "is_active": ("exact",),
        }


class CategoryFilter(django_filters.FilterSet):
    class Meta:
        model = SettingCategory
        fields = {"slug": ("exact",), "is_system": ("exact",), "is_active": ("exact",)}


class FeatureFlagFilter(django_filters.FilterSet):
    class Meta:
        model = FeatureFlag
        fields = {
            "key": ("exact", "icontains"),
            "environment": ("exact",),
            "is_enabled": ("exact",),
        }


class ModuleFilter(django_filters.FilterSet):
    class Meta:
        model = ModuleRegistry
        fields = {
            "code": ("exact", "icontains"),
            "group": ("exact",),
            "is_enabled": ("exact",),
            "installation_status": ("exact",),
            "operational_status": ("exact",),
        }


class PolicyFilter(django_filters.FilterSet):
    class Meta:
        model = PlatformPolicy
        fields = {"key": ("exact", "icontains"), "policy_type": ("exact",), "is_active": ("exact",)}


class MaintenanceFilter(django_filters.FilterSet):
    class Meta:
        model = MaintenanceWindow
        fields = {"status": ("exact",), "maintenance_type": ("exact",), "is_emergency": ("exact",)}


class AuditFilter(django_filters.FilterSet):
    class Meta:
        model = ConfigurationAuditEvent
        fields = {
            "action": ("exact", "icontains"),
            "object_type": ("exact",),
            "object_id": ("exact",),
            "actor": ("exact",),
        }

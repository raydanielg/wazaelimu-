from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AdminHealthView,
    ConfigurationAuditEventViewSet,
    ConfigurationStatusView,
    FeatureFlagViewSet,
    LivenessView,
    MaintenanceWindowViewSet,
    ModuleRegistryViewSet,
    PlatformPolicyViewSet,
    PlatformSettingViewSet,
    PublicConfigView,
    PublicFeaturesView,
    PublicMaintenanceView,
    PublicStatusView,
    ReadinessView,
    SettingCategoryViewSet,
)

router = DefaultRouter()
router.register("admin/settings", PlatformSettingViewSet, basename="core-admin-settings")
router.register("admin/categories", SettingCategoryViewSet, basename="core-admin-categories")
router.register("admin/feature-flags", FeatureFlagViewSet, basename="core-admin-feature-flags")
router.register("admin/modules", ModuleRegistryViewSet, basename="core-admin-modules")
router.register("admin/policies", PlatformPolicyViewSet, basename="core-admin-policies")
router.register("admin/maintenance", MaintenanceWindowViewSet, basename="core-admin-maintenance")
router.register(
    "admin/configuration/audit", ConfigurationAuditEventViewSet, basename="core-admin-audit"
)

urlpatterns = [
    path("public/config/", PublicConfigView.as_view(), name="core-public-config"),
    path("public/features/", PublicFeaturesView.as_view(), name="core-public-features"),
    path("public/status/", PublicStatusView.as_view(), name="core-public-status"),
    path("public/maintenance/", PublicMaintenanceView.as_view(), name="core-public-maintenance"),
    path("health/live/", LivenessView.as_view(), name="core-health-live"),
    path("health/ready/", ReadinessView.as_view(), name="core-health-ready"),
    path("admin/health/", AdminHealthView.as_view(), name="core-admin-health"),
    path(
        "admin/configuration/status/",
        ConfigurationStatusView.as_view(),
        name="core-admin-configuration-status",
    ),
    path("", include(router.urls)),
]

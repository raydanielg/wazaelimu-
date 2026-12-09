from django.contrib import admin

from .models import (
    ConfigurationAuditEvent,
    FeatureFlag,
    MaintenanceWindow,
    ModuleDependency,
    ModuleRegistry,
    PlatformPolicy,
    PlatformPolicyRevision,
    PlatformSetting,
    SettingCategory,
    SettingRevision,
)


class ProtectedDeleteMixin:
    actions = ("delete_selected",)

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions


@admin.register(SettingCategory)
class SettingCategoryAdmin(ProtectedDeleteMixin, admin.ModelAdmin):
    list_display = ("name", "slug", "display_order", "is_system", "is_active", "updated_at")
    list_filter = ("is_system", "is_active")
    search_fields = ("name", "slug", "description")
    ordering = ("display_order", "name")


@admin.register(PlatformSetting)
class PlatformSettingAdmin(ProtectedDeleteMixin, admin.ModelAdmin):
    list_display = (
        "key",
        "name",
        "category",
        "data_type",
        "is_public",
        "is_sensitive",
        "is_editable",
        "version",
        "updated_at",
    )
    list_filter = ("category", "data_type", "is_public", "is_sensitive", "is_editable", "is_active")
    search_fields = ("key", "name", "description")
    readonly_fields = ("version", "created_at", "updated_at", "created_by", "updated_by")
    list_select_related = ("category",)

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        if obj and obj.is_sensitive:
            fields.extend(("default_value", "current_value"))
        return fields


@admin.register(SettingRevision)
class SettingRevisionAdmin(admin.ModelAdmin):
    list_display = ("setting", "version", "actor", "source", "correlation_id", "created_at")
    list_filter = ("source", "created_at")
    search_fields = ("setting__key", "correlation_id")
    readonly_fields = (
        "setting",
        "version",
        "previous_value",
        "new_value",
        "change_reason",
        "actor",
        "source",
        "correlation_id",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(FeatureFlag)
class FeatureFlagAdmin(ProtectedDeleteMixin, admin.ModelAdmin):
    list_display = (
        "key",
        "name",
        "environment",
        "is_enabled",
        "rollout_percentage",
        "is_public",
        "updated_at",
    )
    list_filter = ("environment", "is_enabled", "is_public")
    search_fields = ("key", "name", "description")


class ModuleDependencyInline(admin.TabularInline):
    model = ModuleDependency
    fk_name = "module"
    extra = 0


@admin.register(ModuleRegistry)
class ModuleRegistryAdmin(ProtectedDeleteMixin, admin.ModelAdmin):
    list_display = (
        "code",
        "name",
        "group",
        "version",
        "installation_status",
        "operational_status",
        "is_enabled",
        "is_critical",
    )
    list_filter = (
        "group",
        "installation_status",
        "operational_status",
        "is_enabled",
        "is_critical",
    )
    search_fields = ("code", "name", "description", "app_label")
    inlines = (ModuleDependencyInline,)


@admin.register(ModuleDependency)
class ModuleDependencyAdmin(admin.ModelAdmin):
    list_display = ("module", "depends_on", "created_at")
    search_fields = ("module__code", "depends_on__code")


@admin.register(PlatformPolicy)
class PlatformPolicyAdmin(ProtectedDeleteMixin, admin.ModelAdmin):
    list_display = (
        "key",
        "name",
        "policy_type",
        "version",
        "is_active",
        "effective_from",
        "effective_until",
    )
    list_filter = ("policy_type", "is_active")
    search_fields = ("key", "name", "description")
    readonly_fields = ("version", "created_at", "updated_at")


@admin.register(PlatformPolicyRevision)
class PlatformPolicyRevisionAdmin(admin.ModelAdmin):
    list_display = ("policy", "version", "actor", "created_at")
    readonly_fields = (
        "policy",
        "version",
        "previous_configuration",
        "new_configuration",
        "change_reason",
        "actor",
        "correlation_id",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(MaintenanceWindow)
class MaintenanceWindowAdmin(ProtectedDeleteMixin, admin.ModelAdmin):
    list_display = (
        "title",
        "maintenance_type",
        "status",
        "starts_at",
        "expected_ends_at",
        "is_emergency",
    )
    list_filter = ("maintenance_type", "status", "is_emergency")
    search_fields = ("title", "reason", "public_message")
    readonly_fields = (
        "actual_ended_at",
        "created_by",
        "activated_by",
        "deactivated_by",
        "created_at",
        "updated_at",
    )


@admin.register(ConfigurationAuditEvent)
class ConfigurationAuditEventAdmin(admin.ModelAdmin):
    list_display = ("action", "object_type", "object_id", "actor", "correlation_id", "created_at")
    list_filter = ("action", "object_type", "created_at")
    search_fields = ("object_id", "correlation_id", "actor__username")
    readonly_fields = (
        "actor",
        "action",
        "object_type",
        "object_id",
        "safe_metadata",
        "correlation_id",
        "source_ip",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

from apps.core.models import PlatformSetting, SettingCategory


def public_settings_queryset():
    return PlatformSetting.objects.filter(
        is_active=True, is_public=True, is_sensitive=False
    ).select_related("category")


def settings_queryset():
    return PlatformSetting.objects.select_related("category", "created_by", "updated_by")


def categories_queryset():
    return SettingCategory.objects.all().order_by("display_order", "name")

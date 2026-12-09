from rest_framework import serializers

from apps.core.models import SettingCategory


class SettingCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = SettingCategory
        fields = (
            "id",
            "name",
            "slug",
            "description",
            "display_order",
            "is_system",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

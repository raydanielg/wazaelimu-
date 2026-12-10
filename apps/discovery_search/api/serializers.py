from rest_framework import serializers

from apps.users.models import CustomerProfile


class SearchResultSerializer(serializers.Serializer):
    resource_id = serializers.UUIDField()
    public_id = serializers.CharField()
    slug = serializers.CharField()
    title = serializers.CharField()
    short_description = serializers.CharField(allow_blank=True)
    resource_type = serializers.CharField()
    category = serializers.DictField()
    subject = serializers.DictField()
    education_level = serializers.DictField()
    curriculum = serializers.DictField()
    creator_display_name = serializers.CharField(allow_blank=True)
    language = serializers.CharField()
    price = serializers.DictField()
    thumbnail_reference = serializers.CharField(allow_null=True)
    average_rating = serializers.CharField(allow_null=True)
    rating_count = serializers.IntegerField()
    published_at = serializers.DateTimeField()
    detail_path = serializers.CharField()


class DiscoveryEnvelopeSerializer(serializers.Serializer):
    success = serializers.BooleanField()
    message = serializers.CharField()
    data = serializers.JSONField()
    meta = serializers.JSONField()


class DiscoveryPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomerProfile
        fields = (
            "preferred_resource_formats",
            "learning_interest_references",
            "education_level_reference",
            "preferred_learning_language",
            "allow_personalized_recommendations",
        )
        read_only_fields = ("education_level_reference",)

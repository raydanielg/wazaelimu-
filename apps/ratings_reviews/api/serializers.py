from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.ratings_reviews.models import REPORT_REASONS, ResourceReview, ReviewReport
from apps.ratings_reviews.services.policy import RatingPolicy


class ReviewSubmitSerializer(serializers.Serializer):
    rating_value = serializers.IntegerField(min_value=1, max_value=5)
    review_title = serializers.CharField(max_length=120, required=False, allow_blank=True)
    review_body = serializers.CharField(max_length=3000, required=False, allow_blank=True)
    idempotency_key = serializers.CharField(max_length=180, required=False, allow_blank=False)

    def validate_rating_value(self, value):
        if value > RatingPolicy().maximum_rating():
            raise serializers.ValidationError("Rating exceeds the configured scale.")
        return value

    def validate(self, attrs):
        unknown = set(self.initial_data) - {
            "rating_value",
            "review_title",
            "review_body",
            "idempotency_key",
        }
        if unknown:
            raise serializers.ValidationError(
                {field: "This field is not accepted." for field in sorted(unknown)}
            )
        return attrs


class ReviewUpdateSerializer(serializers.Serializer):
    rating_value = serializers.IntegerField(min_value=1, max_value=5, required=False)
    review_title = serializers.CharField(max_length=120, required=False, allow_blank=True)
    review_body = serializers.CharField(max_length=3000, required=False, allow_blank=True)
    idempotency_key = serializers.CharField(max_length=180, required=False, allow_blank=False)
    reason = serializers.CharField(max_length=240, required=False, allow_blank=True)

    def validate_rating_value(self, value):
        if value > RatingPolicy().maximum_rating():
            raise serializers.ValidationError("Rating exceeds the configured scale.")
        return value

    def validate(self, attrs):
        unknown = set(self.initial_data) - {
            "rating_value",
            "review_title",
            "review_body",
            "idempotency_key",
            "reason",
        }
        if unknown:
            raise serializers.ValidationError(
                {field: "This field is not accepted." for field in sorted(unknown)}
            )
        if not {"rating_value", "review_title", "review_body"} & set(attrs):
            raise serializers.ValidationError("At least one review field must be updated.")
        return attrs


class ReviewReportCreateSerializer(serializers.Serializer):
    report_reason = serializers.ChoiceField(choices=REPORT_REASONS)
    additional_details = serializers.CharField(max_length=1000, required=False, allow_blank=True)


class ReviewReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReviewReport
        fields = ("id", "report_reason", "status", "created_at")
        read_only_fields = fields


class ReviewReportAdminSerializer(serializers.ModelSerializer):
    review_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = ReviewReport
        fields = (
            "id",
            "review_id",
            "report_reason",
            "additional_details",
            "status",
            "moderation_reference_id",
            "created_at",
            "resolved_at",
        )
        read_only_fields = fields


class ReviewPublicSerializer(serializers.ModelSerializer):
    author_display_label = serializers.SerializerMethodField()
    verified_interaction_label = serializers.SerializerMethodField()

    class Meta:
        model = ResourceReview
        fields = (
            "id",
            "resource_id",
            "rating_value",
            "review_title",
            "review_body",
            "author_display_label",
            "eligibility_type",
            "verified_interaction_label",
            "published_at",
        )

    @staticmethod
    @extend_schema_field(serializers.CharField())
    def get_author_display_label(review):
        profile = getattr(review.author, "profile", None)
        privacy = getattr(review.author, "privacy_settings", None)
        if (
            profile
            and privacy
            and profile.visibility == "public"
            and privacy.profile_visibility == "public"
            and privacy.is_discoverable
            and privacy.show_display_name
            and profile.display_name
        ):
            return profile.display_name
        return "Anonymous customer"

    @staticmethod
    @extend_schema_field(serializers.CharField())
    def get_verified_interaction_label(review):
        return {
            "verified_purchase": "Verified purchase",
            "institutional_license": "Institutional access",
            "approved_free_access": "Approved free access",
            "other_approved_interaction": "Approved interaction",
        }.get(review.eligibility_type, "Verified interaction")


class ReviewCustomerSerializer(serializers.ModelSerializer):
    verified_interaction_label = serializers.SerializerMethodField()

    class Meta:
        model = ResourceReview
        fields = (
            "id",
            "resource_id",
            "resource_version_id",
            "rating_value",
            "review_title",
            "review_body",
            "eligibility_type",
            "verified_interaction_label",
            "review_status",
            "created_at",
            "edited_at",
            "published_at",
        )
        read_only_fields = fields

    @staticmethod
    @extend_schema_field(serializers.CharField())
    def get_verified_interaction_label(review):
        return ReviewPublicSerializer.get_verified_interaction_label(review)


class ReviewAdminSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResourceReview
        fields = (
            "id",
            "resource_id",
            "resource_version_id",
            "rating_value",
            "review_title",
            "review_body",
            "eligibility_type",
            "review_status",
            "risk_level",
            "risk_reasons",
            "moderation_reference_id",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class ModerationActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=("publish", "reject", "hide", "remove", "restore"))
    reason_code = serializers.CharField(max_length=80)
    reason = serializers.CharField(max_length=500)

    def validate_reason(self, value):
        if not value.strip():
            raise serializers.ValidationError("Reason is required.")
        return value.strip()


class IntegrityResolutionSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=("reviewed", "cleared", "confirmed"))
    reason = serializers.CharField(max_length=300)

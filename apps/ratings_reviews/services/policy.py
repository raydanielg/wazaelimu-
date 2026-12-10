from apps.core.models import PlatformSetting
from apps.ratings_reviews.models import ELIGIBILITY_TYPES


class RatingPolicy:
    VERSION = "1"
    DEFAULT_GRANT_SOURCES = (
        "purchase",
        "institutional_license",
        "approved_free_access",
    )
    GRANT_SOURCE_ELIGIBILITY = {
        "purchase": "verified_purchase",
        "institutional_license": "institutional_license",
        "approved_free_access": "approved_free_access",
        "authorized_manual_grant": "other_approved_interaction",
        "replacement_entitlement": "other_approved_interaction",
    }

    def value(self, key, default):
        setting = PlatformSetting.objects.filter(key=key, is_active=True).only("current_value").first()
        return setting.current_value if setting else default

    def eligible_grant_sources(self):
        value = self.value("ratings.eligible_grant_sources", list(self.DEFAULT_GRANT_SOURCES))
        if not isinstance(value, list) or any(
            not isinstance(item, str) or item not in self.GRANT_SOURCE_ELIGIBILITY
            for item in value
        ):
            return self.DEFAULT_GRANT_SOURCES
        return tuple(dict.fromkeys(value))

    def maximum_rating(self):
        value = self.value("ratings.scale_max", 5)
        return value if isinstance(value, int) and not isinstance(value, bool) and value in {3, 4, 5} else 5

    def submission_burst_threshold(self):
        value = self.value("ratings.submission_burst_threshold", 4)
        return value if isinstance(value, int) and value >= 1 else 4

    def review_text_enabled(self):
        return self.value("reviews.text_enabled", True) is True

    def edit_requires_moderation(self):
        return self.value("reviews.edit_requires_moderation", True) is True

    @staticmethod
    def valid_eligibility_type(value):
        return value in {choice[0] for choice in ELIGIBILITY_TYPES}

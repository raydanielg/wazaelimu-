import re
import zoneinfo

from django.db import transaction
from django.utils import timezone

from apps.users.constants import (
    CHANNELS,
    DATE_FORMATS,
    LANGUAGES,
    NOTIFICATIONS,
    RESOURCE_FORMATS,
    TIME_FORMATS,
)
from apps.users.exceptions import MediaUnavailableError, ProfileValidationError
from apps.users.models import (
    CustomerProfile,
    NotificationPreference,
    ProfileAuditEvent,
    ProfilePrivacySetting,
    UserPreference,
    UserProfile,
)

CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
HTML = re.compile(r"<[^>]*>")


def clean_text(value, maxlen, field):
    value = (value or "").strip()
    if len(value) > maxlen or CONTROL.search(value) or HTML.search(value):
        raise ProfileValidationError(
            f"{field} is invalid.", details={field: ["invalid or unsafe value"]}
        )
    return value


def audit(actor, subject, event, fields=(), resource=None, metadata=None):
    ProfileAuditEvent.objects.create(
        actor=actor,
        subject=subject,
        event_type=event,
        changed_fields=list(fields),
        resource_type=resource or "",
        safe_metadata=metadata or {},
    )


class ProfileInitializationService:
    @transaction.atomic
    def initialize(self, user):
        profile, _ = UserProfile.objects.get_or_create(user=user)
        pref, _ = UserPreference.objects.get_or_create(user=user)
        privacy, _ = ProfilePrivacySetting.objects.get_or_create(user=user)
        for code in NOTIFICATIONS:
            for ch in CHANNELS:
                NotificationPreference.objects.get_or_create(
                    user=user,
                    notification_code=code,
                    channel=ch,
                    defaults={"is_enabled": ch == "in_app"},
                )
        ProfileCompletionService().calculate(user)
        return profile, pref, privacy


class ProfileCompletionService:
    FIELDS = (
        ("display_name", 20),
        ("identity_names", 20),
        ("biography", 15),
        ("avatar", 20),
        ("language", 15),
        ("customer", 10),
    )

    def calculate(self, user):
        profile, _ = UserProfile.objects.get_or_create(user=user)
        pref, _ = UserPreference.objects.get_or_create(user=user)
        score = 0
        missing = []
        checks = {
            "display_name": bool(profile.display_name),
            "identity_names": bool(user.first_name and user.last_name),
            "biography": bool(profile.biography),
            "avatar": bool(profile.avatar_asset_reference),
            "language": pref.preferred_language in LANGUAGES,
            "customer": CustomerProfile.objects.filter(user=user).exists(),
        }
        for key, weight in self.FIELDS:
            if checks[key]:
                score += weight
            else:
                missing.append(key)
        profile.completion_percentage = score
        profile.is_profile_complete = score >= 80
        if profile.is_profile_complete and not profile.completed_at:
            profile.completed_at = timezone.now()
        profile.save(
            update_fields=(
                "completion_percentage",
                "is_profile_complete",
                "completed_at",
                "updated_at",
            )
        )
        return {"percentage": score, "complete": profile.is_profile_complete, "missing": missing}


class ProfileService:
    def update(self, actor, user, data):
        if actor.id != user.id:
            raise ProfileValidationError(
                "Only profile owner updates are supported by this service."
            )
        profile, _ = UserProfile.objects.get_or_create(user=user)
        changed = []
        for field in ("display_name", "biography"):
            if field in data:
                setattr(
                    profile,
                    field,
                    clean_text(data[field], 120 if field == "display_name" else 1000, field),
                )
                changed.append(field)
        if "visibility" in data:
            if data["visibility"] not in ("private", "limited", "public"):
                raise ProfileValidationError("Invalid visibility.")
            profile.visibility = data["visibility"]
            changed.append("visibility")
        profile.save()
        audit(actor, user, "profile.updated", changed)
        ProfileCompletionService().calculate(user)
        return profile

    def update_identity_name(self, actor, user, first_name, last_name):
        if actor.id != user.id:
            raise ProfileValidationError("Cannot update another user identity.")
        user.first_name = clean_text(first_name, 150, "first_name")
        user.last_name = clean_text(last_name, 150, "last_name")
        user.save(update_fields=("first_name", "last_name", "updated_at"))
        audit(actor, user, "identity.name_updated", ["first_name", "last_name"])
        ProfileCompletionService().calculate(user)
        return user

    def public_projection(self, user):
        profile = UserProfile.objects.filter(user=user).first()
        privacy = ProfilePrivacySetting.objects.filter(user=user).first()
        if (
            not profile
            or not privacy
            or privacy.profile_visibility != "public"
            or not privacy.is_discoverable
            or profile.visibility != "public"
        ):
            return None
        return {
            "display_name": profile.display_name if privacy.show_display_name else "",
            "biography": profile.biography if privacy.show_biography else "",
            "avatar_asset_reference": str(profile.avatar_asset_reference)
            if privacy.show_avatar and profile.avatar_asset_reference
            else None,
        }


class PreferenceService:
    def validate(self, data):
        if "preferred_language" in data and data["preferred_language"] not in LANGUAGES:
            raise ProfileValidationError("Unsupported language.")
        if "preferred_timezone" in data:
            try:
                zoneinfo.ZoneInfo(data["preferred_timezone"])
            except Exception:
                raise ProfileValidationError("Invalid timezone.") from None
        if "date_format" in data and data["date_format"] not in DATE_FORMATS:
            raise ProfileValidationError("Invalid date format.")
        if "time_format" in data and data["time_format"] not in TIME_FORMATS:
            raise ProfileValidationError("Invalid time format.")
        for key, allowed in {
            "accessibility_preferences": {
                "reduced_motion",
                "high_contrast",
                "text_scale",
                "display_density",
                "accessible_reading",
            },
            "interface_preferences": {"density", "theme"},
            "discovery_preferences": {"formats", "language"},
        }.items():
            if key in data and (not isinstance(data[key], dict) or set(data[key]) - allowed):
                raise ProfileValidationError("Invalid preference schema.")

    def update(self, user, data):
        self.validate(data)
        pref, _ = UserPreference.objects.get_or_create(user=user)
        changed = []
        for f in (
            "preferred_language",
            "preferred_timezone",
            "date_format",
            "time_format",
            "accessibility_preferences",
            "interface_preferences",
            "discovery_preferences",
        ):
            if f in data:
                setattr(pref, f, data[f])
                changed.append(f)
        pref.save()
        audit(user, user, "preferences.updated", changed)
        return pref


class CustomerProfileService:
    FORMATS = set(RESOURCE_FORMATS)

    def initialize(self, user):
        obj, created = CustomerProfile.objects.get_or_create(user=user)
        if created:
            audit(user, user, "customer_profile.initialized", resource="customer_profile")
        return obj, created

    def update(self, user, data):
        obj, _ = self.initialize(user)
        changed = []
        if "preferred_resource_formats" in data:
            vals = data["preferred_resource_formats"]
            if not isinstance(vals, list) or any(v not in self.FORMATS for v in vals):
                raise ProfileValidationError("Invalid resource format preference.")
            obj.preferred_resource_formats = vals
            changed.append("preferred_resource_formats")
        if "learning_interest_references" in data:
            vals = data["learning_interest_references"]
            if not isinstance(vals, list) or len(str(vals)) > 2000:
                raise ProfileValidationError("Invalid learning interests.")
            obj.learning_interest_references = vals
            changed.append("learning_interest_references")
        if "allow_personalized_recommendations" in data:
            obj.allow_personalized_recommendations = bool(
                data["allow_personalized_recommendations"]
            )
            changed.append("allow_personalized_recommendations")
        if "preferred_learning_language" in data:
            if data["preferred_learning_language"] not in LANGUAGES:
                raise ProfileValidationError("Unsupported language.")
            obj.preferred_learning_language = data["preferred_learning_language"]
            changed.append("preferred_learning_language")
        obj.save()
        audit(user, user, "customer_profile.updated", changed)
        return obj


class NotificationPreferenceService:
    def update(self, user, code, channels):
        if code not in NOTIFICATIONS:
            raise ProfileValidationError("Unknown notification code.")
        mandatory = NOTIFICATIONS[code].get("mandatory", False)
        out = []
        for ch, enabled in channels.items():
            if ch not in CHANNELS:
                raise ProfileValidationError("Invalid notification channel.")
            if mandatory and not enabled:
                enabled = True
            obj, _ = NotificationPreference.objects.update_or_create(
                user=user,
                notification_code=code,
                channel=ch,
                defaults={"is_enabled": bool(enabled)},
            )
            out.append(obj)
        audit(
            user,
            user,
            "notification_preferences.updated",
            [code],
            metadata={"channels": sorted(channels)},
        )
        return out


class PrivacyService:
    def update(self, user, data):
        obj, _ = ProfilePrivacySetting.objects.get_or_create(user=user)
        allowed = (
            "profile_visibility",
            "is_discoverable",
            "show_display_name",
            "show_biography",
            "show_avatar",
            "allow_personalized_recommendations",
        )
        changed = []
        for f in allowed:
            if f in data:
                if f == "profile_visibility" and data[f] not in ("private", "limited", "public"):
                    raise ProfileValidationError("Invalid visibility.")
                setattr(obj, f, data[f])
                changed.append(f)
        obj.save()
        audit(user, user, "privacy.updated", changed)
        return obj


class MediaAdapter:
    def validate_reference(self, user, asset):
        raise MediaUnavailableError("Media module integration is not yet available.")


class ProfileImageService:
    def finalize(self, user, asset):
        return MediaAdapter().validate_reference(user, asset)

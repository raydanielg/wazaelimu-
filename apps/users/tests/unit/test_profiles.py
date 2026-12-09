import pytest

from apps.users.exceptions import ProfileValidationError
from apps.users.models import NotificationPreference, UserProfile
from apps.users.services.profile_service import (
    CustomerProfileService,
    NotificationPreferenceService,
    PreferenceService,
    ProfileInitializationService,
    ProfileService,
)

pytestmark = pytest.mark.django_db


def test_initialization_idempotent_private_defaults(user):
    ProfileInitializationService().initialize(user)
    ProfileInitializationService().initialize(user)
    assert UserProfile.objects.filter(user=user).count() == 1
    assert user.privacy_settings.profile_visibility == "private"
    assert not user.privacy_settings.is_discoverable
    assert NotificationPreference.objects.filter(user=user).count() >= 32


def test_profile_update_validation_and_audit(user):
    p = ProfileService().update(user, user, {"display_name": "Student One", "biography": "Hello"})
    assert p.display_name == "Student One"
    assert user.profile_audit_events.filter(event_type="profile.updated").exists()


def test_reject_script_and_mass_assignment(user):
    with pytest.raises(ProfileValidationError):
        ProfileService().update(user, user, {"display_name": "<script>x</script>"})
    p = ProfileService().update(user, user, {"email": "bad@example.com", "display_name": "Safe"})
    assert user.email != "bad@example.com" and p.display_name == "Safe"


def test_preferences_validation(user):
    pref = PreferenceService().update(
        user,
        {
            "preferred_language": "sw",
            "preferred_timezone": "Africa/Dar_es_Salaam",
            "accessibility_preferences": {"reduced_motion": True},
        },
    )
    assert pref.preferred_language == "sw"
    with pytest.raises(ProfileValidationError):
        PreferenceService().update(user, {"preferred_language": "xx"})
    with pytest.raises(ProfileValidationError):
        PreferenceService().update(user, {"preferred_timezone": "Bad/Zone"})
    with pytest.raises(ProfileValidationError):
        PreferenceService().update(user, {"accessibility_preferences": {"script": "x"}})


def test_customer_profile_validation(user):
    obj, created = CustomerProfileService().initialize(user)
    assert created
    obj = CustomerProfileService().update(user, {"preferred_resource_formats": ["ebook", "video"]})
    assert obj.preferred_resource_formats == ["ebook", "video"]
    with pytest.raises(ProfileValidationError):
        CustomerProfileService().update(user, {"preferred_resource_formats": ["exe"]})


def test_mandatory_notification_cannot_disable(user):
    objs = NotificationPreferenceService().update(
        user, "security.alert", {"email": False, "sms": False}
    )
    assert all(o.is_enabled for o in objs)


def test_public_projection_private_by_default(user):
    ProfileInitializationService().initialize(user)
    assert ProfileService().public_projection(user) is None

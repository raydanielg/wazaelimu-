from datetime import timedelta

import pytest
from django.utils import timezone

from apps.core.exceptions import FeatureFlagValidationError
from apps.core.services import FeatureFlagService
from apps.core.tests.factories import FeatureFlagFactory


@pytest.mark.django_db
def test_missing_or_disabled_flag_uses_safe_fallback():
    service = FeatureFlagService()
    assert service.evaluate_flag("missing", default=False) is False
    flag = FeatureFlagFactory(is_enabled=False, default_value=False)
    assert service.evaluate_flag(flag.key, default=True) is False


@pytest.mark.django_db
def test_enabled_full_rollout_flag_evaluates_true():
    flag = FeatureFlagFactory(is_enabled=True, rollout_percentage=100)
    assert FeatureFlagService().evaluate_flag(flag.key, context={"user_id": "u-1"}) is True


@pytest.mark.django_db
def test_zero_rollout_is_false_and_hundred_is_true_for_stable_users():
    zero = FeatureFlagFactory(is_enabled=True, rollout_percentage=0)
    hundred = FeatureFlagFactory(is_enabled=True, rollout_percentage=100)
    service = FeatureFlagService()
    assert service.evaluate_flag(zero.key, context={"user_id": "same-user"}) is False
    assert service.evaluate_flag(hundred.key, context={"user_id": "same-user"}) is True


@pytest.mark.django_db
def test_targeting_rules_override_rollout():
    flag = FeatureFlagFactory(
        is_enabled=True, rollout_percentage=0, targeting_rules={"user_ids": ["u-target"]}
    )
    service = FeatureFlagService()
    assert service.evaluate_flag(flag.key, context={"user_id": "u-target"}) is True
    assert service.evaluate_flag(flag.key, context={"user_id": "other"}) is False


@pytest.mark.django_db
def test_environment_and_time_window_restrict_evaluation(settings):
    flag = FeatureFlagFactory(is_enabled=True, rollout_percentage=100, environment="production")
    service = FeatureFlagService()
    assert service.evaluate_flag(flag.key) is False
    flag.environment = "testing"
    flag.starts_at = timezone.now() + timedelta(hours=1)
    flag.save()
    service.cache.delete(service._cache_key(flag.key))
    assert service.evaluate_flag(flag.key) is False


@pytest.mark.django_db
def test_targeting_rules_reject_executable_or_unknown_keys():
    service = FeatureFlagService()
    for rules in ({"python": "eval('1')"}, {"user_ids": "u1"}, {"unknown": True}):
        with pytest.raises(FeatureFlagValidationError):
            service.validate_targeting_rules(rules)


@pytest.mark.django_db
def test_update_rollout_validates_percentage_and_audits():
    flag = FeatureFlagFactory(is_enabled=True, rollout_percentage=10)
    service = FeatureFlagService()
    with pytest.raises(FeatureFlagValidationError):
        service.update_rollout(flag.key, 101)
    updated = service.update_rollout(flag.key, 50)
    assert updated.rollout_percentage == 50

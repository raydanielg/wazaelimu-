from datetime import timedelta

import pytest
from django.utils import timezone

from apps.core.exceptions import PolicyValidationError
from apps.core.services import PolicyService
from apps.core.tests.factories import PlatformPolicyFactory


@pytest.mark.django_db
def test_policy_schema_rejects_additional_or_unsafe_keys():
    service = PolicyService()
    with pytest.raises(PolicyValidationError):
        service.validate_policy_configuration(
            "platform.registration", {"allow_public_registration": True, "unexpected": True}
        )
    with pytest.raises(PolicyValidationError):
        service.validate_policy_configuration("platform.registration", {"password": "bad"})


@pytest.mark.django_db
def test_policy_update_increments_version_and_keeps_history():
    policy = PlatformPolicyFactory(
        key="platform.availability", configuration={"public_catalogue": True}
    )
    updated = PolicyService().update_policy(policy.key, {"public_catalogue": False}, reason="test")
    assert updated.version == 2
    assert updated.revisions.count() == 2
    assert updated.revisions.get(version=2).previous_configuration == {"public_catalogue": True}


@pytest.mark.django_db
def test_policy_evaluation_respects_active_state_and_effective_window():
    active = PlatformPolicyFactory(
        key="platform.active-test", configuration={"public_catalogue": True}
    )
    result = PolicyService().evaluate_policy(active.key)
    assert result["active"] is True
    active.effective_from = timezone.now() + timedelta(days=1)
    active.save()
    assert PolicyService().evaluate_policy(active.key)["active"] is False

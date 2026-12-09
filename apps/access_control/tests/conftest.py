import uuid
from types import SimpleNamespace

import pytest
from django.core.cache import cache
from django.utils import timezone

from apps.access_control.bootstrap import bootstrap_rbac
from apps.access_control.constants import GLOBAL_SCOPE_ID
from apps.access_control.models import Role, UserRoleAssignment
from apps.identity.tests.conftest import create_verified_user


@pytest.fixture(autouse=True)
def seeded_rbac(db):
    cache.clear()
    bootstrap_rbac()
    yield
    cache.clear()


@pytest.fixture
def api_client():
    from rest_framework.test import APIClient

    return APIClient()


@pytest.fixture
def rbac_user(db):
    return create_verified_user(email=f"rbac-{uuid.uuid4().hex[:10]}@example.com")


@pytest.fixture
def other_rbac_user(db):
    return create_verified_user(email=f"other-{uuid.uuid4().hex[:10]}@example.com")


def grant_role(user, role_code, scope_type="global", scope_id=None, status="active"):
    role = Role.objects.get(code=role_code)
    return UserRoleAssignment.objects.create(
        user=user,
        role=role,
        scope_type=scope_type,
        scope_id=scope_id or uuid.UUID(GLOBAL_SCOPE_ID),
        status=status,
        approval_status="approved",
        activated_at=timezone.now() if status == "active" else None,
    )


@pytest.fixture
def privileged_context():
    now = timezone.now()
    return SimpleNamespace(auth_session=SimpleNamespace(mfa_verified_at=now, created_at=now))


class DummyObject:
    def __init__(self, owner_id):
        self.id = uuid.uuid4()
        self.user_id = owner_id
        self._meta = SimpleNamespace(label_lower="tests.dummyobject")

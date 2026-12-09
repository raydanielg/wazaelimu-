import pytest
from django.core.cache import cache

from apps.access_control.bootstrap import bootstrap_rbac
from apps.access_control.tests.conftest import grant_role
from apps.identity.tests.conftest import create_verified_user, unique_email
from apps.users.bootstrap import bootstrap_user_profiles


@pytest.fixture(autouse=True)
def seeded(db):
    cache.clear()
    bootstrap_rbac()
    bootstrap_user_profiles()
    yield
    cache.clear()


@pytest.fixture
def user(db):
    return create_verified_user(email=unique_email("profile"))


@pytest.fixture
def customer_user(user):
    grant_role(user, "student_customer")
    return user

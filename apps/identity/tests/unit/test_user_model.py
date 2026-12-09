import pytest
from django.db import IntegrityError
from django.test import override_settings

from apps.identity.models import User
from apps.identity.tests.conftest import PASSWORD, unique_email, unique_phone

pytestmark = pytest.mark.django_db


def test_user_created_with_normalized_email():
    email = unique_email("CaseUser")
    user = User.objects.create_user(username="emailuser", email=email.upper(), password=PASSWORD)
    assert user.email == email.lower()
    assert user.check_password(PASSWORD)


def test_user_created_with_normalized_tanzanian_phone():
    phone = unique_phone()
    user = User.objects.create_user(username="phoneuser", phone_number=phone, password=PASSWORD)
    assert user.phone_number == phone
    assert user.email is None


def test_user_requires_at_least_one_identifier():
    with pytest.raises(ValueError):
        User.objects.create_user(username="noidentifier", password=PASSWORD)


def test_duplicate_email_is_prevented_case_insensitively():
    email = unique_email()
    User.objects.create_user(username="one", email=email, password=PASSWORD)
    with pytest.raises(IntegrityError):
        User.objects.create_user(username="two", email=email.upper(), password=PASSWORD)


def test_duplicate_phone_is_prevented():
    phone = unique_phone()
    User.objects.create_user(username="one", phone_number=phone, password=PASSWORD)
    with pytest.raises(IntegrityError):
        User.objects.create_user(username="two", phone_number=phone, password=PASSWORD)


def test_create_superuser_sets_privileged_flags_and_verified_state():
    user = User.objects.create_superuser(username="root", email=unique_email(), password=PASSWORD)
    assert user.is_staff and user.is_superuser
    assert user.account_status == "active"
    assert user.is_verified


def test_user_created_with_both_email_and_phone():
    user = User.objects.create_user(
        username="combined-user",
        email="Combined@Example.COM",
        phone_number="+255712345678",
        password=PASSWORD,
    )
    assert user.email == "combined@example.com"
    assert user.phone_number == "+255712345678"


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.Argon2PasswordHasher"])
def test_password_is_argon2_hashed_and_not_stored_plaintext():
    user = User.objects.create_user(
        username="hash-user", email="hash@example.com", password=PASSWORD
    )
    assert user.password != PASSWORD
    assert user.password.startswith("argon2")
    assert user.check_password(PASSWORD)

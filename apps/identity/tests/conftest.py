import uuid

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.identity.models import User

PASSWORD = "Str0ng!Passw0rd2026"


@pytest.fixture(autouse=True)
def clear_identity_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api_client():
    return APIClient()


def unique_email(prefix="user"):
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"


def unique_phone(index=0):
    # Valid Tanzanian mobile test-shape numbers, unique per invocation.
    return f"+25571{str(uuid.uuid4().int)[:7].ljust(7, '0')}"


def registration_payload(email="__default__", phone=None, **overrides):
    resolved_email = unique_email() if email == "__default__" else email
    payload = {
        "password": PASSWORD,
        "password_confirm": PASSWORD,
        "first_name": "Test",
        "last_name": "User",
        "preferred_channel": "email" if resolved_email else "phone",
    }
    if resolved_email is not None:
        payload["email"] = resolved_email
    if phone:
        payload["phone_number"] = phone
    payload.update(overrides)
    return payload


def register(client, **overrides):
    payload = registration_payload(**overrides)
    response = client.post("/api/v1/identity/register/", payload, format="json")
    return response, payload


def verify_registration(client, register_response, payload):
    code = register_response.json()["data"]["development_otp"]
    channel = payload.get("preferred_channel", "email")
    destination = payload["email"] if channel == "email" else payload["phone_number"]
    purpose = "email_verification" if channel == "email" else "phone_verification"
    return client.post(
        "/api/v1/identity/verify-contact/",
        {"destination": destination, "destination_type": channel, "purpose": purpose, "code": code},
        format="json",
    )


def create_verified_user(email=None, phone=None, password=PASSWORD, **extra):
    user = User.objects.create_user(
        username=f"u{uuid.uuid4().hex[:12]}",
        email=email or unique_email(),
        phone_number=phone,
        password=password,
        account_status="active",
        is_verified=True,
        **extra,
    )
    if user.email:
        user.email_verified_at = user.date_joined
    if user.phone_number:
        user.phone_verified_at = user.date_joined
    user.save()
    return user


def login(client, identifier, password=PASSWORD):
    return client.post(
        "/api/v1/identity/login/",
        {
            "identifier": identifier,
            "password": password,
            "device": {"name": "pytest", "platform": "test"},
        },
        format="json",
    )


def auth_client_for(user):
    client = APIClient()
    response = login(client, user.email or user.phone_number)
    assert response.status_code == 200, response.content
    token = response.json()["data"]["tokens"]["access"]
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client, response.json()["data"]["tokens"]

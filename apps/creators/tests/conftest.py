from types import SimpleNamespace

import pytest
from django.core.cache import cache
from django.utils import timezone

from apps.access_control.bootstrap import bootstrap_rbac
from apps.access_control.tests.conftest import grant_role
from apps.core.models import PlatformPolicy
from apps.creators.bootstrap import bootstrap_creator_management
from apps.creators.models import CreatorAgreementVersion, PublisherAgreementVersion
from apps.identity.tests.conftest import create_verified_user, unique_email


@pytest.fixture(autouse=True)
def seeded_module05(db):
    cache.clear()
    bootstrap_rbac()
    bootstrap_creator_management()
    PlatformPolicy.objects.filter(key="creators.verification_requirements").update(
        configuration={"verification_required": True, "required_evidence_types": ["identity"]}
    )
    PlatformPolicy.objects.filter(key="publishers.verification_requirements").update(
        configuration={"verification_required": True, "required_evidence_types": ["business_registration"]}
    )
    yield
    cache.clear()


@pytest.fixture
def privileged_context():
    now = timezone.now()
    return SimpleNamespace(auth_session=SimpleNamespace(mfa_verified_at=now, created_at=now))


@pytest.fixture
def applicant(db):
    user = create_verified_user(email=unique_email("creator"))
    grant_role(user, "student_customer")
    return user


@pytest.fixture
def reviewer(db):
    user = create_verified_user(email=unique_email("reviewer"))
    grant_role(user, "reviewer_moderator")
    return user


@pytest.fixture
def other_user(db):
    user = create_verified_user(email=unique_email("member"))
    grant_role(user, "student_customer")
    return user


def creator_agreement():
    return CreatorAgreementVersion.objects.create(
        agreement_code="creator_terms", title="Creator Agreement", version="1.0", language="en",
        content_hash="a" * 64, effective_from=timezone.now(), status="published", is_required=True,
    )


def publisher_agreement():
    return PublisherAgreementVersion.objects.create(
        agreement_code="publisher_terms", title="Publisher Agreement", version="1.0", language="en",
        content_hash="b" * 64, effective_from=timezone.now(), status="published", is_required=True,
    )

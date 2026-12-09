from types import SimpleNamespace

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.utils import timezone

from apps.access_control.bootstrap import bootstrap_rbac
from apps.access_control.tests.conftest import grant_role
from apps.identity.tests.conftest import create_verified_user, unique_email
from apps.organizations.bootstrap import bootstrap_organizations
from apps.organizations.services.institution_application_service import (
    InstitutionApplicationService,
)
from apps.organizations.services.organization_application_service import (
    OrganizationApplicationService,
)


@pytest.fixture(autouse=True)
def seeded_module06(db):
    cache.clear()
    call_command("bootstrap_core", verbosity=0)
    bootstrap_rbac()
    bootstrap_organizations()
    yield
    cache.clear()


@pytest.fixture
def privileged_context():
    now = timezone.now()
    return SimpleNamespace(auth_session=SimpleNamespace(mfa_verified_at=now, created_at=now))


@pytest.fixture
def applicant(db):
    user = create_verified_user(email=unique_email("org-applicant"))
    grant_role(user, "student_customer")
    return user


@pytest.fixture
def admin(db):
    user = create_verified_user(email=unique_email("org-admin"))
    grant_role(user, "administrator")
    return user


@pytest.fixture
def other_user(db):
    user = create_verified_user(email=unique_email("org-member"))
    grant_role(user, "student_customer")
    return user


@pytest.fixture
def approved_organization(applicant, admin, privileged_context):
    service = OrganizationApplicationService()
    app = service.create(
        applicant,
        {
            "proposed_name": "Test Education Group",
            "proposed_type": "education_group",
            "country_code": "tz",
            "description": "Testing organization",
        },
    )
    app = service.submit(applicant, app)
    app = service.approve(admin, app, context=privileged_context)
    cache.clear()
    return app.organization


@pytest.fixture
def approved_institution(applicant, admin, privileged_context, approved_organization):
    service = InstitutionApplicationService()
    app = service.create(
        applicant,
        approved_organization,
        {
            "proposed_institution_name": "Test Primary School",
            "institution_type": "primary_school",
        },
    )
    app = service.submit(applicant, app)
    app = service.approve(admin, app, context=privileged_context)
    cache.clear()
    return app.institution

import pytest
from django.core.cache import cache

from apps.organizations.exceptions import OrganizationValidationError
from apps.organizations.services.institution_application_service import (
    InstitutionApplicationService,
)
from apps.organizations.services.organization_application_service import (
    OrganizationApplicationService,
)


@pytest.mark.django_db
def test_select_for_update_outer_join_regression_institution_approval(
    applicant, admin, privileged_context, approved_organization
):
    service = InstitutionApplicationService()
    app = service.create(
        applicant,
        approved_organization,
        {"proposed_institution_name": "Regression School", "institution_type": "primary_school"},
    )
    app = service.submit(applicant, app)
    app = service.approve(admin, app, context=privileged_context)
    cache.clear()
    assert app.status == "approved"


@pytest.mark.django_db
def test_application_rejection_requires_reason(applicant, admin, privileged_context):
    service = OrganizationApplicationService()
    app = service.create(
        applicant,
        {"proposed_name": "Reject Org", "proposed_type": "education_group", "country_code": "tz"},
    )
    app = service.submit(applicant, app)
    with pytest.raises(OrganizationValidationError):
        service.reject(admin, app, reason_code="", context=privileged_context)

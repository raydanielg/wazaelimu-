import pytest
from django.db import IntegrityError

from apps.organizations.models import Branch, OrganizationApplication


@pytest.mark.django_db
def test_unique_active_organization_application_constraint(applicant):
    OrganizationApplication.objects.create(
        applicant_user=applicant,
        proposed_name="Constraint Org",
        proposed_type="education_group",
        country_code="TZ",
    )
    with pytest.raises(IntegrityError):
        OrganizationApplication.objects.create(
            applicant_user=applicant,
            proposed_name="Constraint Org",
            proposed_type="education_group",
            country_code="TZ",
        )


@pytest.mark.django_db
def test_one_active_primary_branch_database_constraint(approved_institution):
    Branch.objects.create(
        institution=approved_institution,
        name="Main",
        branch_code="MAIN",
        status="active",
        is_primary=True,
    )
    with pytest.raises(IntegrityError):
        Branch.objects.create(
            institution=approved_institution,
            name="Second",
            branch_code="SECOND",
            status="active",
            is_primary=True,
        )

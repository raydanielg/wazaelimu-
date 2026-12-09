import pytest

from apps.creators.exceptions import CreatorIntegrationUnavailable, CreatorPermissionDenied
from apps.creators.models import PublisherMembership
from apps.creators.services.creator_service import CreatorOnboardingService
from apps.creators.services.media_service import PrivateMediaAdapter
from apps.creators.services.publisher_service import PublisherMembershipService
from apps.creators.tests.workflows.test_publisher_workflow import complete_publisher


@pytest.mark.django_db
def test_media_asset_reference_fails_closed_until_module11(applicant):
    with pytest.raises(CreatorIntegrationUnavailable):
        PrivateMediaAdapter().validate_evidence_reference(applicant, "00000000-0000-0000-0000-000000000001", "identity")


@pytest.mark.django_db
def test_unapproved_creator_cannot_enable_public_profile(applicant):
    profile = CreatorOnboardingService().create_application(applicant, {"creator_type": "teacher", "proposed_public_name": "Private Creator"}).creator_profile
    with pytest.raises(CreatorPermissionDenied):
        CreatorOnboardingService().update_profile(applicant, profile, {"public_profile_status": "public"})


@pytest.mark.django_db
def test_member_cannot_change_own_membership_type(applicant, reviewer, privileged_context):
    approved = complete_publisher(applicant, reviewer, privileged_context)
    membership = PublisherMembership.objects.get(publisher=approved.publisher_profile, user=applicant)
    with pytest.raises(CreatorPermissionDenied):
        PublisherMembershipService().change_membership(applicant, membership, "contributor", privileged_context)

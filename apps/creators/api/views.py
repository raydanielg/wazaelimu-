from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView

from apps.access_control.services.authorization_service import AuthorizationService
from apps.common.pagination.standard import StandardResultsPagination
from apps.common.responses.standard import success_response
from apps.creators.exceptions import (
    CreatorNotFound,
    CreatorPermissionDenied,
    CreatorValidationError,
)
from apps.creators.models import (
    CreatorAgreementAcceptance,
    CreatorAgreementVersion,
    CreatorApplication,
    CreatorProfile,
    CreatorVerificationCase,
    CreatorVerificationEvidence,
    PublisherAgreementAcceptance,
    PublisherAgreementVersion,
    PublisherApplication,
    PublisherMembership,
    PublisherProfile,
    PublisherVerificationCase,
    PublisherVerificationEvidence,
)
from apps.creators.services.agreement_service import (
    CreatorAgreementService,
    PublisherAgreementService,
)
from apps.creators.services.creator_service import (
    CreatorOnboardingService,
    CreatorReviewService,
    CreatorStatusService,
    CreatorVerificationService,
)
from apps.creators.services.publisher_service import (
    PublisherMembershipService,
    PublisherOnboardingService,
    PublisherReviewService,
    PublisherStatusService,
    PublisherVerificationService,
)
from apps.identity.models import User

from .serializers import (
    AdminCreatorApplicationSerializer,
    AdminPublisherApplicationSerializer,
    CreatorAgreementAcceptanceSerializer,
    CreatorAgreementVersionSerializer,
    CreatorApplicationSerializer,
    CreatorEvidenceSerializer,
    CreatorProfileSerializer,
    CreatorVerificationCaseSerializer,
    HistorySerializer,
    PublicCreatorSerializer,
    PublicPublisherSerializer,
    PublisherAgreementAcceptanceSerializer,
    PublisherAgreementVersionSerializer,
    PublisherApplicationSerializer,
    PublisherEvidenceSerializer,
    PublisherMembershipSerializer,
    PublisherProfileSerializer,
    PublisherVerificationCaseSerializer,
)


def require(req, permission):
    if not AuthorizationService().has_permission(req.user, permission, req):
        raise CreatorPermissionDenied()


def paginated(req, queryset, serializer):
    pager = StandardResultsPagination()
    page = pager.paginate_queryset(queryset, req)
    return pager.get_paginated_response(serializer(page, many=True).data)


def creator_profile(req):
    profile = CreatorProfile.objects.filter(user=req.user).first()
    if not profile:
        raise CreatorNotFound("Creator profile not found.")
    return profile


def current_creator_application(req):
    app = CreatorApplication.objects.filter(applicant_user=req.user).order_by("-created_at").first()
    if not app:
        raise CreatorNotFound("Creator application not found.")
    return app


def publisher_for_user(req):
    publisher_id = req.query_params.get("publisher_id") or req.data.get("publisher_id")
    memberships = PublisherMembership.objects.filter(user=req.user, status="active").select_related("publisher")
    if publisher_id:
        membership = memberships.filter(publisher_id=publisher_id).first()
    else:
        membership = memberships.first()
    if not membership:
        raise CreatorNotFound("Accessible publisher profile not found.")
    return membership.publisher


def current_publisher_application(req):
    app = PublisherApplication.objects.filter(applicant_user=req.user).order_by("-created_at").first()
    if not app:
        raise CreatorNotFound("Publisher application not found.")
    return app


class Base(APIView):
    permission_classes = (IsAuthenticated,)


@extend_schema(tags=["Creator Profiles"])
class MyCreatorView(Base):
    serializer_class = CreatorProfileSerializer

    def get(self, req):
        require(req, "creators.profile.view_own")
        return success_response(CreatorProfileSerializer(creator_profile(req)).data, request=req)

    def patch(self, req):
        require(req, "creators.profile.update_own")
        obj = CreatorOnboardingService().update_profile(req.user, creator_profile(req), req.data)
        return success_response(CreatorProfileSerializer(obj).data, message="Creator profile updated.", request=req)


@extend_schema(tags=["Creator Profiles"])
class MyCreatorStatusView(Base):
    serializer_class = CreatorProfileSerializer
    def get(self, req):
        require(req, "creators.profile.view_own")
        obj = creator_profile(req)
        return success_response({"verification_status": obj.verification_status, "application_status": obj.application_status, "operational_status": obj.operational_status, "public_profile_status": obj.public_profile_status}, request=req)


@extend_schema(tags=["Creator Profiles"])
class MyCreatorHistoryView(Base):
    serializer_class = HistorySerializer
    def get(self, req):
        require(req, "creators.profile.view_own")
        obj = creator_profile(req)
        return success_response(HistorySerializer(obj.status_history.all(), many=True).data, request=req)


@extend_schema(tags=["Creator Profiles"])
class SubmitCreatorProfileReviewView(Base):
    serializer_class = CreatorApplicationSerializer

    def post(self, req):
        require(req, "creators.application.submit")
        app = CreatorOnboardingService().submit(req.user, current_creator_application(req))
        return success_response(CreatorApplicationSerializer(app).data, message="Creator profile submitted for review.", request=req)


@extend_schema(tags=["Creator Public Storefront"])
class PublicCreatorView(APIView):
    permission_classes = (AllowAny,)
    serializer_class = PublicCreatorSerializer

    def get(self, req, slug):
        obj = CreatorProfile.objects.filter(public_slug=slug, operational_status="active", application_status="approved", verification_status="verified", public_profile_status__in=("public", "limited")).first()
        if not obj:
            raise CreatorNotFound("Public creator profile unavailable.")
        return success_response(PublicCreatorSerializer(obj).data, request=req)


@extend_schema(tags=["Creator Applications"])
class CreatorApplicationsView(Base):
    serializer_class = CreatorApplicationSerializer

    def post(self, req):
        require(req, "creators.application.create")
        app = CreatorOnboardingService().create_application(req.user, req.data)
        return success_response(CreatorApplicationSerializer(app).data, status_code=201, message="Creator application created.", request=req)


@extend_schema(tags=["Creator Applications"])
class MyCreatorApplicationView(Base):
    serializer_class = CreatorApplicationSerializer
    def get(self, req):
        require(req, "creators.application.view_own")
        return success_response(CreatorApplicationSerializer(current_creator_application(req)).data, request=req)


@extend_schema(tags=["Creator Applications"])
class CreatorApplicationDetailView(Base):
    serializer_class = CreatorApplicationSerializer
    def get_object(self, req, pk):
        app = get_object_or_404(CreatorApplication, pk=pk)
        if app.applicant_user_id != req.user.id:
            raise CreatorPermissionDenied()
        return app

    def get(self, req, pk):
        require(req, "creators.application.view_own")
        return success_response(CreatorApplicationSerializer(self.get_object(req, pk)).data, request=req)

    def patch(self, req, pk):
        require(req, "creators.application.update_draft")
        app = CreatorOnboardingService().update_draft(req.user, self.get_object(req, pk), req.data)
        return success_response(CreatorApplicationSerializer(app).data, message="Application updated.", request=req)


@extend_schema(tags=["Creator Applications"])
class CreatorApplicationActionView(Base):
    serializer_class = CreatorApplicationSerializer
    def post(self, req, pk, action):
        app = CreatorApplicationDetailView().get_object(req, pk)
        service = CreatorOnboardingService()
        if action == "submit" or action == "resubmit":
            require(req, "creators.application.submit")
            app = service.submit(req.user, app)
            message = "Creator application submitted successfully."
        elif action == "withdraw":
            require(req, "creators.application.withdraw")
            app = service.withdraw(req.user, app)
            message = "Creator application withdrawn."
        else:
            raise CreatorNotFound()
        return success_response(CreatorApplicationSerializer(app).data, message=message, request=req)


@extend_schema(tags=["Creator Verification"])
class CreatorVerificationView(Base):
    serializer_class = CreatorVerificationCaseSerializer
    def get_case(self, req):
        app = current_creator_application(req)
        case = app.verification_cases.order_by("-created_at").first()
        if not case:
            raise CreatorNotFound("Verification case not found.")
        return case

    def get(self, req):
        require(req, "creators.verification.view_own")
        return success_response(CreatorVerificationCaseSerializer(self.get_case(req)).data, request=req)

    def post(self, req):
        require(req, "creators.verification.submit")
        case = self.get_case(req)
        return success_response(CreatorVerificationCaseSerializer(case).data, message="Verification case is available for evidence submission.", request=req)


@extend_schema(tags=["Creator Verification"])
class CreatorEvidenceView(CreatorVerificationView):
    serializer_class = CreatorEvidenceSerializer
    def get(self, req):
        require(req, "creators.verification.view_own")
        return success_response(CreatorEvidenceSerializer(self.get_case(req).evidence.all(), many=True).data, request=req)

    def post(self, req):
        require(req, "creators.verification.evidence.submit")
        evidence = CreatorVerificationService().submit_evidence(req.user, self.get_case(req), req.data)
        return success_response(CreatorEvidenceSerializer(evidence).data, status_code=201, message="Verification evidence submitted.", request=req)


@extend_schema(tags=["Creator Verification"])
class CreatorEvidenceDetailView(CreatorVerificationView):
    serializer_class = CreatorEvidenceSerializer
    def delete(self, req, pk):
        require(req, "creators.verification.evidence.submit")
        evidence = get_object_or_404(CreatorVerificationEvidence, pk=pk, verification_case=self.get_case(req))
        if evidence.reviewed_at:
            raise CreatorValidationError("Reviewed evidence cannot be deleted; it is preserved for audit.")
        evidence.delete()
        return success_response({"deleted": True}, status_code=204, request=req)


@extend_schema(tags=["Creator Agreements"])
class CreatorAgreementListView(Base):
    serializer_class = CreatorAgreementVersionSerializer
    def get(self, req):
        return success_response(CreatorAgreementVersionSerializer(CreatorAgreementService().required_versions(), many=True).data, request=req)


@extend_schema(tags=["Creator Agreements"])
class CreatorAgreementDetailView(Base):
    serializer_class = CreatorAgreementVersionSerializer
    def get(self, req, pk):
        obj = get_object_or_404(CreatorAgreementVersion, pk=pk, status="published")
        return success_response(CreatorAgreementVersionSerializer(obj).data, request=req)

    def post(self, req, pk):
        obj = get_object_or_404(CreatorAgreementVersion, pk=pk, status="published")
        acceptance = CreatorAgreementService().accept_creator(req.user, creator_profile(req), obj, req, explicit_acceptance=bool(req.data.get("accepted")))
        return success_response(CreatorAgreementAcceptanceSerializer(acceptance).data, status_code=201, message="Creator agreement accepted.", request=req)


@extend_schema(tags=["Creator Agreements"])
class MyCreatorAgreementsView(Base):
    serializer_class = CreatorAgreementAcceptanceSerializer
    def get(self, req):
        return success_response(CreatorAgreementAcceptanceSerializer(CreatorAgreementAcceptance.objects.filter(creator_profile=creator_profile(req)), many=True).data, request=req)


@extend_schema(tags=["Publisher Profiles"])
class MyPublisherView(Base):
    serializer_class = PublisherProfileSerializer

    def get(self, req):
        require(req, "publishers.profile.view_own")
        return success_response(PublisherProfileSerializer(publisher_for_user(req)).data, request=req)

    def patch(self, req):
        require(req, "publishers.profile.update_own")
        obj = PublisherOnboardingService().update_profile(req.user, publisher_for_user(req), req.data, req)
        return success_response(PublisherProfileSerializer(obj).data, message="Publisher profile updated.", request=req)


@extend_schema(tags=["Publisher Profiles"])
class MyPublisherStatusView(Base):
    serializer_class = PublisherProfileSerializer
    def get(self, req):
        require(req, "publishers.profile.view_own")
        obj = publisher_for_user(req)
        return success_response({"verification_status": obj.verification_status, "application_status": obj.application_status, "operational_status": obj.operational_status, "public_profile_status": obj.public_profile_status}, request=req)


@extend_schema(tags=["Publisher Profiles"])
class PublicPublisherView(APIView):
    permission_classes = (AllowAny,)
    serializer_class = PublicPublisherSerializer

    def get(self, req, slug):
        obj = PublisherProfile.objects.filter(public_slug=slug, operational_status="active", application_status="approved", verification_status="verified", public_profile_status__in=("public", "limited")).first()
        if not obj:
            raise CreatorNotFound("Public publisher profile unavailable.")
        return success_response(PublicPublisherSerializer(obj).data, request=req)


@extend_schema(tags=["Publisher Applications"])
class PublisherApplicationsView(Base):
    serializer_class = PublisherApplicationSerializer
    def post(self, req):
        require(req, "publishers.profile.create")
        app = PublisherOnboardingService().create_application(req.user, req.data)
        return success_response(PublisherApplicationSerializer(app).data, status_code=201, message="Publisher application created.", request=req)


@extend_schema(tags=["Publisher Applications"])
class MyPublisherApplicationView(Base):
    serializer_class = PublisherApplicationSerializer
    def get(self, req):
        require(req, "publishers.application.view_own")
        return success_response(PublisherApplicationSerializer(current_publisher_application(req)).data, request=req)


@extend_schema(tags=["Publisher Applications"])
class PublisherApplicationDetailView(Base):
    serializer_class = PublisherApplicationSerializer
    def get_object(self, req, pk):
        app = get_object_or_404(PublisherApplication, pk=pk)
        if app.applicant_user_id != req.user.id:
            raise CreatorPermissionDenied()
        return app

    def get(self, req, pk):
        require(req, "publishers.application.view_own")
        return success_response(PublisherApplicationSerializer(self.get_object(req, pk)).data, request=req)

    def patch(self, req, pk):
        app = PublisherOnboardingService().update_draft(req.user, self.get_object(req, pk), req.data)
        return success_response(PublisherApplicationSerializer(app).data, message="Publisher application updated.", request=req)


@extend_schema(tags=["Publisher Applications"])
class PublisherApplicationActionView(Base):
    serializer_class = PublisherApplicationSerializer
    def post(self, req, pk, action):
        app = PublisherApplicationDetailView().get_object(req, pk)
        service = PublisherOnboardingService()
        if action in {"submit", "resubmit"}:
            require(req, "publishers.application.submit")
            app = service.submit(req.user, app)
            message = "Publisher application submitted."
        elif action == "withdraw":
            app = service.withdraw(req.user, app)
            message = "Publisher application withdrawn."
        else:
            raise CreatorNotFound()
        return success_response(PublisherApplicationSerializer(app).data, message=message, request=req)


@extend_schema(tags=["Publisher Verification"])
class PublisherVerificationView(Base):
    serializer_class = PublisherVerificationCaseSerializer
    def get_case(self, req):
        app = current_publisher_application(req)
        case = app.verification_cases.order_by("-created_at").first()
        if not case:
            raise CreatorNotFound("Publisher verification case not found.")
        return case

    def get(self, req):
        return success_response(PublisherVerificationCaseSerializer(self.get_case(req)).data, request=req)

    def post(self, req):
        require(req, "publishers.verification.submit")
        return success_response(PublisherVerificationCaseSerializer(self.get_case(req)).data, message="Publisher verification case is available.", request=req)


@extend_schema(tags=["Publisher Verification"])
class PublisherEvidenceView(PublisherVerificationView):
    serializer_class = PublisherEvidenceSerializer
    def get(self, req):
        return success_response(PublisherEvidenceSerializer(self.get_case(req).evidence.all(), many=True).data, request=req)

    def post(self, req):
        require(req, "publishers.verification.submit")
        evidence = PublisherVerificationService().submit_evidence(req.user, self.get_case(req), req.data)
        return success_response(PublisherEvidenceSerializer(evidence).data, status_code=201, message="Publisher evidence submitted.", request=req)


@extend_schema(tags=["Publisher Membership"])
class PublisherMembersView(Base):
    serializer_class = PublisherMembershipSerializer
    def get(self, req):
        publisher = publisher_for_user(req)
        require_scoped = AuthorizationService().has_scoped_permission(req.user, "publishers.members.view", {"type": "publisher", "id": str(publisher.id)}, req)
        if not require_scoped:
            raise CreatorPermissionDenied()
        return success_response(PublisherMembershipSerializer(publisher.memberships.all(), many=True).data, request=req)

    def post(self, req):
        publisher = publisher_for_user(req)
        invitee = get_object_or_404(User, pk=req.data.get("user"))
        membership = PublisherMembershipService().invite(req.user, publisher, invitee, req.data.get("membership_type", "contributor"), req)
        return success_response(PublisherMembershipSerializer(membership).data, status_code=201, message="Publisher member invited.", request=req)


@extend_schema(tags=["Publisher Membership"])
class PublisherMembershipDetailView(Base):
    serializer_class = PublisherMembershipSerializer
    def post(self, req, pk, action):
        membership = get_object_or_404(PublisherMembership, pk=pk)
        service = PublisherMembershipService()
        if action == "accept":
            obj = service.accept(req.user, membership)
        elif action == "revoke":
            obj = service.revoke(req.user, membership, req.data.get("reason_code", "membership_revoked"), req)
        elif action == "accept-ownership":
            obj = service.accept_ownership_transfer(req.user, membership)
        elif action == "change-membership":
            obj = service.change_membership(req.user, membership, req.data.get("membership_type", ""), req)
        else:
            raise CreatorNotFound()
        return success_response(PublisherMembershipSerializer(obj).data, message="Membership operation completed.", request=req)


@extend_schema(tags=["Publisher Membership"])
class PublisherOwnershipTransferView(Base):
    serializer_class = PublisherMembershipSerializer
    def post(self, req):
        publisher = publisher_for_user(req)
        target = get_object_or_404(PublisherMembership, pk=req.data.get("membership"), publisher=publisher)
        event = PublisherMembershipService().initiate_ownership_transfer(req.user, publisher, target, req)
        return success_response({"transfer_reference": str(event.id), "status": "pending_acceptance"}, status_code=201, message="Ownership transfer requires target acceptance.", request=req)


@extend_schema(tags=["Publisher Agreements"])
class PublisherAgreementListView(Base):
    serializer_class = PublisherAgreementVersionSerializer
    def get(self, req):
        return success_response(PublisherAgreementVersionSerializer(PublisherAgreementService().required_versions(), many=True).data, request=req)


@extend_schema(tags=["Publisher Agreements"])
class PublisherAgreementDetailView(Base):
    serializer_class = PublisherAgreementVersionSerializer
    def get(self, req, pk):
        obj = get_object_or_404(PublisherAgreementVersion, pk=pk, status="published")
        return success_response(PublisherAgreementVersionSerializer(obj).data, request=req)

    def post(self, req, pk):
        obj = get_object_or_404(PublisherAgreementVersion, pk=pk, status="published")
        acceptance = PublisherAgreementService().accept_publisher(req.user, publisher_for_user(req), obj, req, explicit_acceptance=bool(req.data.get("accepted")))
        return success_response(PublisherAgreementAcceptanceSerializer(acceptance).data, status_code=201, message="Publisher agreement accepted.", request=req)


@extend_schema(tags=["Publisher Agreements"])
class MyPublisherAgreementsView(Base):
    serializer_class = PublisherAgreementAcceptanceSerializer
    def get(self, req):
        return success_response(PublisherAgreementAcceptanceSerializer(PublisherAgreementAcceptance.objects.filter(publisher_profile=publisher_for_user(req)), many=True).data, request=req)


@extend_schema(tags=["Creator Administration"])
class AdminCreatorListView(Base):
    serializer_class = CreatorProfileSerializer
    def get(self, req):
        require(req, "creators.verification.review")
        return paginated(req, CreatorProfile.objects.select_related("user").order_by("-created_at"), CreatorProfileSerializer)


@extend_schema(tags=["Creator Administration"])
class AdminCreatorApplicationsView(Base):
    serializer_class = AdminCreatorApplicationSerializer
    def get(self, req):
        require(req, "creators.verification.review")
        qs = CreatorApplication.objects.select_related("applicant_user", "creator_profile").order_by("-submitted_at", "-created_at")
        status_filter = req.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)
        return paginated(req, qs, AdminCreatorApplicationSerializer)


@extend_schema(tags=["Creator Administration"])
class AdminCreatorApplicationActionView(Base):
    serializer_class = AdminCreatorApplicationSerializer
    def post(self, req, pk, action):
        app = get_object_or_404(CreatorApplication.objects.select_related("applicant_user", "creator_profile"), pk=pk)
        service = CreatorReviewService()
        if action == "assign-reviewer":
            reviewer = get_object_or_404(User, pk=req.data.get("reviewer"))
            app = service.assign_reviewer(req.user, app, reviewer, req)
        elif action == "request-changes":
            app = service.request_changes(req.user, app, req.data.get("notes", ""), req.data.get("reason_code", "changes_required"), req)
        elif action == "approve":
            app = service.approve(req.user, app, req.data.get("reason_code", "approved"), req.data.get("notes", ""), req)
        elif action == "reject":
            app = service.reject(req.user, app, req.data.get("reason_code", ""), req.data.get("notes", ""), req)
        else:
            raise CreatorNotFound()
        return success_response(AdminCreatorApplicationSerializer(app).data, message="Creator application decision recorded.", request=req)


@extend_schema(tags=["Creator Administration"])
class AdminCreatorDetailView(Base):
    serializer_class = CreatorProfileSerializer
    def get(self, req, pk):
        require(req, "creators.verification.review")
        return success_response(CreatorProfileSerializer(get_object_or_404(CreatorProfile, pk=pk)).data, request=req)

    def post(self, req, pk, action):
        profile = get_object_or_404(CreatorProfile, pk=pk)
        service = CreatorStatusService()
        if action == "suspend":
            obj = service.suspend(req.user, profile, req.data.get("reason_code", "manual_suspension"), req.data.get("reason", ""), req)
        elif action == "restore":
            obj = service.restore(req.user, profile, req.data.get("reason", ""), req)
        else:
            raise CreatorNotFound()
        return success_response(CreatorProfileSerializer(obj).data, message="Creator status updated.", request=req)


@extend_schema(tags=["Creator Administration"])
class AdminCreatorEvidenceActionView(Base):
    serializer_class = CreatorEvidenceSerializer

    def post(self, req, pk, action):
        evidence = get_object_or_404(CreatorVerificationEvidence.objects.select_related("verification_case"), pk=pk)
        if action not in {"approve", "reject"}:
            raise CreatorNotFound()
        obj = CreatorVerificationService().review_evidence(req.user, evidence, action == "approve", req.data.get("reason_code", ""), req)
        return success_response(CreatorEvidenceSerializer(obj).data, message="Creator evidence decision recorded.", request=req)


@extend_schema(tags=["Creator Administration"])
class AdminCreatorVerificationActionView(Base):
    serializer_class = CreatorVerificationCaseSerializer

    def post(self, req, pk, action):
        case = get_object_or_404(CreatorVerificationCase.objects.select_related("application", "creator_profile"), pk=pk)
        if action not in {"approve", "reject"}:
            raise CreatorNotFound()
        obj = CreatorVerificationService().decide_case(req.user, case, action == "approve", req.data.get("reason_code", ""), req)
        return success_response(CreatorVerificationCaseSerializer(obj).data, message="Creator verification decision recorded.", request=req)


@extend_schema(tags=["Publisher Administration"])
class AdminPublisherEvidenceActionView(Base):
    serializer_class = PublisherEvidenceSerializer

    def post(self, req, pk, action):
        evidence = get_object_or_404(PublisherVerificationEvidence.objects.select_related("verification_case"), pk=pk)
        if action not in {"approve", "reject"}:
            raise CreatorNotFound()
        obj = PublisherVerificationService().review_evidence(req.user, evidence, action == "approve", req.data.get("reason_code", ""), req)
        return success_response(PublisherEvidenceSerializer(obj).data, message="Publisher evidence decision recorded.", request=req)


@extend_schema(tags=["Publisher Administration"])
class AdminPublisherVerificationActionView(Base):
    serializer_class = PublisherVerificationCaseSerializer

    def post(self, req, pk, action):
        case = get_object_or_404(PublisherVerificationCase.objects.select_related("application", "publisher_profile"), pk=pk)
        if action not in {"approve", "reject"}:
            raise CreatorNotFound()
        obj = PublisherVerificationService().decide_case(req.user, case, action == "approve", req.data.get("reason_code", ""), req)
        return success_response(PublisherVerificationCaseSerializer(obj).data, message="Publisher verification decision recorded.", request=req)


@extend_schema(tags=["Publisher Administration"])
class AdminPublisherListView(Base):
    serializer_class = PublisherProfileSerializer
    def get(self, req):
        require(req, "publishers.verification.review")
        return paginated(req, PublisherProfile.objects.order_by("-created_at"), PublisherProfileSerializer)


@extend_schema(tags=["Publisher Administration"])
class AdminPublisherApplicationsView(Base):
    serializer_class = AdminPublisherApplicationSerializer
    def get(self, req):
        require(req, "publishers.verification.review")
        qs = PublisherApplication.objects.select_related("applicant_user", "publisher_profile").order_by("-submitted_at", "-created_at")
        status_filter = req.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)
        return paginated(req, qs, AdminPublisherApplicationSerializer)


@extend_schema(tags=["Publisher Administration"])
class AdminPublisherApplicationActionView(Base):
    serializer_class = AdminPublisherApplicationSerializer
    def post(self, req, pk, action):
        app = get_object_or_404(PublisherApplication.objects.select_related("applicant_user", "publisher_profile"), pk=pk)
        service = PublisherReviewService()
        if action == "assign-reviewer":
            reviewer = get_object_or_404(User, pk=req.data.get("reviewer"))
            app = service.assign_reviewer(req.user, app, reviewer, req)
        elif action == "request-changes":
            app = service.request_changes(req.user, app, req.data.get("notes", ""), req.data.get("reason_code", "changes_required"), req)
        elif action == "approve":
            app = service.approve(req.user, app, req.data.get("reason_code", "approved"), req.data.get("notes", ""), req)
        elif action == "reject":
            app = service.reject(req.user, app, req.data.get("reason_code", ""), req.data.get("notes", ""), req)
        else:
            raise CreatorNotFound()
        return success_response(AdminPublisherApplicationSerializer(app).data, message="Publisher application decision recorded.", request=req)


@extend_schema(tags=["Publisher Administration"])
class AdminPublisherDetailView(Base):
    serializer_class = PublisherProfileSerializer
    def post(self, req, pk, action):
        publisher = get_object_or_404(PublisherProfile, pk=pk)
        service = PublisherStatusService()
        if action == "suspend":
            obj = service.suspend(req.user, publisher, req.data.get("reason_code", "manual_suspension"), req.data.get("reason", ""), req)
        elif action == "restore":
            obj = service.restore(req.user, publisher, req.data.get("reason", ""), req)
        else:
            raise CreatorNotFound()
        return success_response(PublisherProfileSerializer(obj).data, message="Publisher status updated.", request=req)

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView

from apps.common.pagination.standard import StandardResultsPagination
from apps.common.responses.standard import success_response
from apps.identity.models import User
from apps.organizations.adapters.access_control.module_03_adapter import (
    Module03AccessControlAdapter,
)
from apps.organizations.api.serializers import (
    AdminInstitutionApplicationSerializer,
    AdminOrganizationApplicationSerializer,
    BranchSerializer,
    CreatorAffiliationSerializer,
    InstitutionApplicationSerializer,
    InstitutionEvidenceSerializer,
    InstitutionMembershipSerializer,
    InstitutionSerializer,
    InstitutionVerificationCaseSerializer,
    LegalEntityEvidenceSerializer,
    LegalEntitySerializer,
    LegalEntityVerificationCaseSerializer,
    OrganizationApplicationSerializer,
    OrganizationAuditEventSerializer,
    OrganizationEvidenceSerializer,
    OrganizationHierarchySerializer,
    OrganizationMembershipSerializer,
    OrganizationSerializer,
    OrganizationVerificationCaseSerializer,
    PublicInstitutionSerializer,
    PublicOrganizationSerializer,
    PublisherLinkSerializer,
)
from apps.organizations.exceptions import (
    OrganizationNotFound,
    OrganizationPermissionDenied,
    OrganizationValidationError,
)
from apps.organizations.models import (
    Branch,
    Institution,
    InstitutionApplication,
    InstitutionMembership,
    LegalEntity,
    Organization,
    OrganizationApplication,
    OrganizationCreatorAffiliation,
    OrganizationMembership,
    OrganizationPublisherLink,
)
from apps.organizations.selectors.branches import branches_for_institution
from apps.organizations.selectors.institutions import (
    institution_applications_for_user,
    institutions_visible_to_user,
)
from apps.organizations.selectors.memberships import institution_members, organization_members
from apps.organizations.selectors.organizations import (
    organization_applications_for_user,
    organizations_visible_to_user,
)
from apps.organizations.selectors.relationships import creator_affiliations, publisher_links
from apps.organizations.services.branch_service import BranchService
from apps.organizations.services.hierarchy_service import HierarchyService
from apps.organizations.services.institution_application_service import (
    InstitutionApplicationService,
)
from apps.organizations.services.institution_invitation_service import InstitutionInvitationService
from apps.organizations.services.institution_membership_service import InstitutionMembershipService
from apps.organizations.services.institution_service import InstitutionService
from apps.organizations.services.legal_entity_service import LegalEntityService
from apps.organizations.services.organization_application_service import (
    OrganizationApplicationService,
)
from apps.organizations.services.organization_invitation_service import (
    OrganizationInvitationService,
)
from apps.organizations.services.organization_membership_service import (
    OrganizationMembershipService,
)
from apps.organizations.services.organization_service import OrganizationService
from apps.organizations.services.relationship_service import RelationshipService
from apps.organizations.services.verification_service import VerificationService

access = Module03AccessControlAdapter()


def paginated(req, queryset, serializer):
    pager = StandardResultsPagination()
    page = pager.paginate_queryset(queryset, req)
    return pager.get_paginated_response(serializer(page, many=True, context={"request": req}).data)


def user_by_reference(data):
    ref = (
        data.get("user")
        or data.get("user_reference")
        or data.get("email")
        or data.get("mobile")
        or ""
    ).strip()
    if not ref:
        raise OrganizationValidationError("A user reference is required.")
    user = (
        User.objects.filter(email__iexact=ref).first()
        or User.objects.filter(phone_number=ref).first()
    )
    if not user and data.get("user"):
        user = User.objects.filter(id=data["user"]).first()
    if not user:
        raise OrganizationNotFound("User not found.")
    return user


def organization_or_404(pk):
    return get_object_or_404(Organization, pk=pk)


def institution_or_404(pk):
    return get_object_or_404(
        Institution.objects.select_related("organization", "legal_entity"), pk=pk
    )


def branch_or_404(pk):
    return get_object_or_404(
        Branch.objects.select_related("institution", "institution__organization"), pk=pk
    )


def legal_or_404(pk):
    return get_object_or_404(LegalEntity.objects.select_related("organization"), pk=pk)


def can_view_org(user, organization, req):
    return access.has_scoped_permission(
        user, "organizations.view_own", "organization", organization.id, req
    ) or access.has_permission(user, "organizations.admin.review", req)


def can_view_institution(user, institution, req):
    return access.has_scoped_permission(
        user, "institutions.view_own", "institution", institution.id, req
    ) or can_view_org(user, institution.organization, req)


def assert_can_view_org(user, organization, req):
    if not can_view_org(user, organization, req):
        raise OrganizationPermissionDenied()


def assert_can_view_institution(user, institution, req):
    if not can_view_institution(user, institution, req):
        raise OrganizationPermissionDenied()


class Base(APIView):
    permission_classes = (IsAuthenticated,)


@extend_schema(tags=["Organization Applications"])
class OrganizationApplicationsView(Base):
    serializer_class = OrganizationApplicationSerializer

    def post(self, req):
        app = OrganizationApplicationService().create(req.user, req.data)
        return success_response(
            OrganizationApplicationSerializer(app).data,
            status_code=201,
            message="Organization application created.",
            request=req,
        )


@extend_schema(tags=["Organization Applications"])
class MyOrganizationApplicationsView(Base):
    serializer_class = OrganizationApplicationSerializer

    def get(self, req):
        return paginated(
            req, organization_applications_for_user(req.user), OrganizationApplicationSerializer
        )


@extend_schema(tags=["Organization Applications"])
class OrganizationApplicationDetailView(Base):
    serializer_class = OrganizationApplicationSerializer

    def get_object(self, req, pk):
        obj = get_object_or_404(OrganizationApplication, pk=pk)
        if obj.applicant_user_id != req.user.id and not access.has_permission(
            req.user, "organizations.admin.review", req
        ):
            raise OrganizationPermissionDenied()
        return obj

    def get(self, req, pk):
        return success_response(
            OrganizationApplicationSerializer(self.get_object(req, pk)).data, request=req
        )

    def patch(self, req, pk):
        obj = OrganizationApplicationService().update_draft(
            req.user, self.get_object(req, pk), req.data
        )
        return success_response(
            OrganizationApplicationSerializer(obj).data,
            message="Organization application updated.",
            request=req,
        )


@extend_schema(tags=["Organization Applications"])
class OrganizationApplicationActionView(Base):
    serializer_class = OrganizationApplicationSerializer

    def post(self, req, pk, action):
        obj = get_object_or_404(OrganizationApplication, pk=pk)
        service = OrganizationApplicationService()
        if action == "submit":
            obj = service.submit(req.user, obj)
        elif action == "withdraw":
            obj = service.withdraw(req.user, obj)
        else:
            raise OrganizationValidationError("Unsupported application action.")
        return success_response(
            OrganizationApplicationSerializer(obj).data,
            message=f"Organization application {action} completed.",
            request=req,
        )


@extend_schema(tags=["Organizations"])
class MyOrganizationsView(Base):
    serializer_class = OrganizationSerializer

    def get(self, req):
        return paginated(req, organizations_visible_to_user(req.user), OrganizationSerializer)


@extend_schema(tags=["Organizations"])
class OrganizationDetailView(Base):
    serializer_class = OrganizationSerializer

    def get(self, req, pk):
        obj = organization_or_404(pk)
        assert_can_view_org(req.user, obj, req)
        return success_response(OrganizationSerializer(obj).data, request=req)

    def patch(self, req, pk):
        obj = OrganizationService().update(req.user, organization_or_404(pk), req.data, context=req)
        return success_response(
            OrganizationSerializer(obj).data, message="Organization updated.", request=req
        )


@extend_schema(tags=["Organization Public Profiles"])
class PublicOrganizationView(APIView):
    serializer_class = PublicOrganizationSerializer
    permission_classes = (AllowAny,)

    def get(self, req, pk):
        obj = Organization.objects.filter(
            pk=pk,
            operational_status="active",
            application_status="approved",
            public_visibility__in=("public", "limited"),
        ).first()
        if not obj:
            raise OrganizationNotFound("Public organization unavailable.")
        return success_response(PublicOrganizationSerializer(obj).data, request=req)


@extend_schema(tags=["Organization Members"])
class OrganizationMembersView(Base):
    serializer_class = OrganizationMembershipSerializer

    def get(self, req, pk):
        obj = organization_or_404(pk)
        assert_can_view_org(req.user, obj, req)
        return paginated(req, organization_members(obj), OrganizationMembershipSerializer)

    def post(self, req, pk):
        obj = organization_or_404(pk)
        data = dict(req.data)
        target = user_by_reference(req.data)
        data["invited_user_id"] = str(target.id)
        invitation, raw_token, delivery = OrganizationInvitationService().create(
            req.user, obj, data, context=req
        )
        payload = {
            "id": invitation.id,
            "status": invitation.status,
            "expires_at": invitation.expires_at,
            "delivery": delivery,
        }
        if __import__("django.conf").conf.settings.DEBUG:
            payload["debug_invitation_token"] = raw_token
        return success_response(
            payload,
            status_code=201,
            message="Organization membership invitation created.",
            request=req,
        )


@extend_schema(tags=["Organization Members"])
class OrganizationMembershipDetailView(Base):
    serializer_class = OrganizationMembershipSerializer

    def post(self, req, pk, action):
        membership = get_object_or_404(
            OrganizationMembership.objects.select_related("organization", "user"), pk=pk
        )
        service = OrganizationMembershipService()
        if action == "revoke":
            membership = service.revoke(
                req.user, membership, reason=req.data.get("reason", ""), context=req
            )
        elif action == "suspend":
            membership = service.suspend(
                req.user, membership, reason=req.data.get("reason", ""), context=req
            )
        elif action == "reinstate":
            membership = service.reinstate(req.user, membership, context=req)
        elif action == "change-type":
            membership = service.change_type(
                req.user, membership, req.data.get("membership_type"), context=req
            )
        else:
            raise OrganizationValidationError("Unsupported membership action.")
        return success_response(
            OrganizationMembershipSerializer(membership).data,
            message="Membership action completed.",
            request=req,
        )


@extend_schema(tags=["Organization Ownership"])
class OrganizationOwnershipTransferView(Base):
    serializer_class = OrganizationMembershipSerializer

    def post(self, req, pk):
        obj = organization_or_404(pk)
        target = user_by_reference(req.data)
        target_membership = OrganizationMembership.objects.filter(
            organization=obj, user=target, status="active"
        ).first()
        if not target_membership:
            raise OrganizationValidationError(
                "Ownership can only transfer to an active member of this organization."
            )
        transfer, raw_token = OrganizationMembershipService().initiate_ownership_transfer(
            req.user, obj, target_membership, reason=req.data.get("reason", ""), context=req
        )
        payload = {"id": transfer.id, "status": transfer.status, "expires_at": transfer.expires_at}
        if __import__("django.conf").conf.settings.DEBUG:
            payload["debug_transfer_token"] = raw_token
        return success_response(
            payload, status_code=201, message="Ownership transfer initiated.", request=req
        )


@extend_schema(tags=["Organization Ownership"])
class OrganizationOwnershipTransferActionView(Base):
    serializer_class = OrganizationMembershipSerializer

    def post(self, req, action, pk=None):
        service = OrganizationMembershipService()
        token = req.data.get("token", "")
        if action == "accept":
            transfer = service.accept_ownership_transfer(req.user, token)
        elif action == "decline":
            transfer = service.decline_transfer(req.user, token)
        else:
            raise OrganizationValidationError("Unsupported ownership transfer action.")
        return success_response(
            {"id": transfer.id, "status": transfer.status},
            message="Ownership transfer action completed.",
            request=req,
        )


@extend_schema(tags=["Legal Entities"])
class LegalEntitiesView(Base):
    serializer_class = LegalEntitySerializer

    def get(self, req, organization_pk):
        org = organization_or_404(organization_pk)
        assert_can_view_org(req.user, org, req)
        return paginated(
            req, org.legal_entities.select_related("registered_address"), LegalEntitySerializer
        )

    def post(self, req, organization_pk):
        org = organization_or_404(organization_pk)
        entity = LegalEntityService().create(req.user, org, req.data, context=req)
        return success_response(
            LegalEntitySerializer(entity, context={"request": req}).data,
            status_code=201,
            message="Legal entity created.",
            request=req,
        )


@extend_schema(tags=["Legal Entities"])
class LegalEntityDetailView(Base):
    serializer_class = LegalEntitySerializer

    def get(self, req, pk):
        obj = legal_or_404(pk)
        assert_can_view_org(req.user, obj.organization, req)
        return success_response(
            LegalEntitySerializer(obj, context={"request": req}).data, request=req
        )

    def patch(self, req, pk):
        obj = LegalEntityService().update(
            req.user, legal_or_404(pk), req.data, reason=req.data.get("reason", ""), context=req
        )
        return success_response(
            LegalEntitySerializer(obj, context={"request": req}).data,
            message="Legal entity updated.",
            request=req,
        )


@extend_schema(tags=["Legal Entities"])
class LegalEntitySubmitVerificationView(Base):
    serializer_class = LegalEntitySerializer

    def post(self, req, pk):
        obj = LegalEntityService().submit_verification(req.user, legal_or_404(pk), context=req)
        return success_response(
            {"id": obj.id, "verification_status": obj.verification_status},
            message="Legal entity verification submitted.",
            request=req,
        )


@extend_schema(tags=["Institutions"])
class MyInstitutionsView(Base):
    serializer_class = InstitutionSerializer

    def get(self, req):
        return paginated(req, institutions_visible_to_user(req.user), InstitutionSerializer)


@extend_schema(tags=["Institutions"])
class OrganizationInstitutionsView(Base):
    serializer_class = InstitutionSerializer

    def get(self, req, organization_pk):
        org = organization_or_404(organization_pk)
        assert_can_view_org(req.user, org, req)
        return paginated(
            req,
            org.institutions.select_related("legal_entity", "primary_address"),
            InstitutionSerializer,
        )

    def post(self, req, organization_pk):
        org = organization_or_404(organization_pk)
        app = InstitutionApplicationService().create(req.user, org, req.data, context=req)
        return success_response(
            InstitutionApplicationSerializer(app).data,
            status_code=201,
            message="Institution application created.",
            request=req,
        )


@extend_schema(tags=["Institution Applications"])
class MyInstitutionApplicationsView(Base):
    serializer_class = InstitutionApplicationSerializer

    def get(self, req):
        return paginated(
            req, institution_applications_for_user(req.user), InstitutionApplicationSerializer
        )


@extend_schema(tags=["Institution Applications"])
class InstitutionApplicationDetailView(Base):
    serializer_class = InstitutionApplicationSerializer

    def get_object(self, req, pk):
        obj = get_object_or_404(
            InstitutionApplication.objects.select_related("proposed_organization"), pk=pk
        )
        if obj.applicant_user_id != req.user.id and not access.has_permission(
            req.user, "institutions.admin.review", req
        ):
            raise OrganizationPermissionDenied()
        return obj

    def get(self, req, pk):
        return success_response(
            InstitutionApplicationSerializer(self.get_object(req, pk)).data, request=req
        )

    def patch(self, req, pk):
        obj = InstitutionApplicationService().update_draft(
            req.user, self.get_object(req, pk), req.data
        )
        return success_response(
            InstitutionApplicationSerializer(obj).data,
            message="Institution application updated.",
            request=req,
        )


@extend_schema(tags=["Institution Applications"])
class InstitutionApplicationActionView(Base):
    serializer_class = InstitutionApplicationSerializer

    def post(self, req, pk, action):
        obj = get_object_or_404(InstitutionApplication, pk=pk)
        service = InstitutionApplicationService()
        if action == "submit":
            obj = service.submit(req.user, obj)
        elif action == "withdraw":
            obj = service.withdraw(req.user, obj)
        else:
            raise OrganizationValidationError("Unsupported application action.")
        return success_response(
            InstitutionApplicationSerializer(obj).data,
            message="Institution application action completed.",
            request=req,
        )


@extend_schema(tags=["Institutions"])
class InstitutionDetailView(Base):
    serializer_class = InstitutionSerializer

    def get(self, req, pk):
        obj = institution_or_404(pk)
        assert_can_view_institution(req.user, obj, req)
        return success_response(InstitutionSerializer(obj).data, request=req)

    def patch(self, req, pk):
        obj = InstitutionService().update(req.user, institution_or_404(pk), req.data, context=req)
        return success_response(
            InstitutionSerializer(obj).data, message="Institution updated.", request=req
        )


@extend_schema(tags=["Institution Public Profiles"])
class PublicInstitutionView(APIView):
    serializer_class = PublicInstitutionSerializer
    permission_classes = (AllowAny,)

    def get(self, req, pk):
        obj = Institution.objects.filter(
            pk=pk,
            operational_status="active",
            application_status="approved",
            public_visibility__in=("public", "limited"),
        ).first()
        if not obj:
            raise OrganizationNotFound("Public institution unavailable.")
        return success_response(PublicInstitutionSerializer(obj).data, request=req)


@extend_schema(tags=["Institution Members"])
class InstitutionMembersView(Base):
    serializer_class = InstitutionMembershipSerializer

    def get(self, req, pk):
        obj = institution_or_404(pk)
        assert_can_view_institution(req.user, obj, req)
        return paginated(req, institution_members(obj), InstitutionMembershipSerializer)

    def post(self, req, pk):
        obj = institution_or_404(pk)
        data = dict(req.data)
        target = user_by_reference(req.data)
        data["invited_user_id"] = str(target.id)
        invitation, raw_token, delivery = InstitutionInvitationService().create(
            req.user, obj, data, context=req
        )
        payload = {
            "id": invitation.id,
            "status": invitation.status,
            "expires_at": invitation.expires_at,
            "delivery": delivery,
        }
        if __import__("django.conf").conf.settings.DEBUG:
            payload["debug_invitation_token"] = raw_token
        return success_response(
            payload,
            status_code=201,
            message="Institution membership invitation created.",
            request=req,
        )


@extend_schema(tags=["Institution Members"])
class InstitutionMembershipDetailView(Base):
    serializer_class = InstitutionMembershipSerializer

    def post(self, req, pk, action):
        membership = get_object_or_404(
            InstitutionMembership.objects.select_related("institution", "user"), pk=pk
        )
        service = InstitutionMembershipService()
        if action == "revoke":
            membership = service.revoke(
                req.user, membership, reason=req.data.get("reason", ""), context=req
            )
        elif action == "suspend":
            membership = service.suspend(
                req.user, membership, reason=req.data.get("reason", ""), context=req
            )
        elif action == "reinstate":
            membership = service.reinstate(req.user, membership, context=req)
        elif action == "change-type":
            membership = service.change_type(
                req.user, membership, req.data.get("membership_type"), context=req
            )
        else:
            raise OrganizationValidationError("Unsupported membership action.")
        return success_response(
            InstitutionMembershipSerializer(membership).data,
            message="Membership action completed.",
            request=req,
        )


@extend_schema(tags=["Institution Ownership"])
class InstitutionOwnershipTransferView(Base):
    serializer_class = InstitutionMembershipSerializer

    def post(self, req, pk):
        obj = institution_or_404(pk)
        target = user_by_reference(req.data)
        target_membership = InstitutionMembership.objects.filter(
            institution=obj, user=target, status="active"
        ).first()
        if not target_membership:
            raise OrganizationValidationError(
                "Ownership can only transfer to an active member of this institution."
            )
        transfer, raw_token = InstitutionMembershipService().initiate_ownership_transfer(
            req.user, obj, target_membership, reason=req.data.get("reason", ""), context=req
        )
        payload = {"id": transfer.id, "status": transfer.status, "expires_at": transfer.expires_at}
        if __import__("django.conf").conf.settings.DEBUG:
            payload["debug_transfer_token"] = raw_token
        return success_response(
            payload, status_code=201, message="Ownership transfer initiated.", request=req
        )


@extend_schema(tags=["Institution Ownership"])
class InstitutionOwnershipTransferActionView(Base):
    serializer_class = InstitutionMembershipSerializer

    def post(self, req, action, pk=None):
        service = InstitutionMembershipService()
        token = req.data.get("token", "")
        if action == "accept":
            transfer = service.accept_ownership_transfer(req.user, token)
        elif action == "decline":
            transfer = service.decline_transfer(req.user, token)
        else:
            raise OrganizationValidationError("Unsupported ownership transfer action.")
        return success_response(
            {"id": transfer.id, "status": transfer.status},
            message="Ownership transfer action completed.",
            request=req,
        )


@extend_schema(tags=["Branches"])
class InstitutionBranchesView(Base):
    serializer_class = BranchSerializer

    def get(self, req, institution_pk):
        obj = institution_or_404(institution_pk)
        assert_can_view_institution(req.user, obj, req)
        return paginated(req, branches_for_institution(obj), BranchSerializer)

    def post(self, req, institution_pk):
        obj = institution_or_404(institution_pk)
        branch = BranchService().create(req.user, obj, req.data, context=req)
        return success_response(
            BranchSerializer(branch).data, status_code=201, message="Branch created.", request=req
        )


@extend_schema(tags=["Branches"])
class BranchDetailView(Base):
    serializer_class = BranchSerializer

    def get(self, req, pk):
        obj = branch_or_404(pk)
        assert_can_view_institution(req.user, obj.institution, req)
        return success_response(BranchSerializer(obj).data, request=req)

    def patch(self, req, pk):
        obj = BranchService().update(req.user, branch_or_404(pk), req.data, context=req)
        return success_response(BranchSerializer(obj).data, message="Branch updated.", request=req)


@extend_schema(tags=["Branches"])
class BranchActionView(Base):
    serializer_class = BranchSerializer

    def post(self, req, pk, action):
        obj = branch_or_404(pk)
        service = BranchService()
        if action in {"active", "inactive", "suspended"}:
            obj = service.transition(req.user, obj, action, context=req)
        elif action == "set-primary":
            obj = service.set_primary(req.user, obj, context=req)
        else:
            raise OrganizationValidationError("Unsupported branch action.")
        return success_response(
            BranchSerializer(obj).data, message="Branch action completed.", request=req
        )


@extend_schema(tags=["Organization Hierarchy"])
class OrganizationHierarchyView(Base):
    serializer_class = OrganizationHierarchySerializer

    def get(self, req, pk):
        org = organization_or_404(pk)
        assert_can_view_org(req.user, org, req)
        tree = HierarchyService().organization_tree(org)
        data = {
            "organization": OrganizationSerializer(tree["organization"]).data,
            "legal_entities": LegalEntitySerializer(
                tree["legal_entities"], many=True, context={"request": req}
            ).data,
            "institutions": [
                {
                    "institution": InstitutionSerializer(item["institution"]).data,
                    "branches": BranchSerializer(item["branches"], many=True).data,
                }
                for item in tree["institutions"]
            ],
        }
        return success_response(data, request=req)


def case_for(kind, pk):
    if kind == "organization":
        return get_object_or_404(
            __import__(
                "apps.organizations.models", fromlist=["OrganizationVerificationCase"]
            ).OrganizationVerificationCase.objects.select_related("organization"),
            pk=pk,
        )
    if kind == "institution":
        return get_object_or_404(
            __import__(
                "apps.organizations.models", fromlist=["InstitutionVerificationCase"]
            ).InstitutionVerificationCase.objects.select_related(
                "institution", "institution__organization"
            ),
            pk=pk,
        )
    return get_object_or_404(
        __import__(
            "apps.organizations.models", fromlist=["LegalEntityVerificationCase"]
        ).LegalEntityVerificationCase.objects.select_related(
            "legal_entity", "legal_entity__organization"
        ),
        pk=pk,
    )


def evidence_for(kind, pk):
    from apps.organizations.models import (
        InstitutionVerificationEvidence,
        LegalEntityVerificationEvidence,
        OrganizationVerificationEvidence,
    )

    cls = {
        "organization": OrganizationVerificationEvidence,
        "institution": InstitutionVerificationEvidence,
        "legal_entity": LegalEntityVerificationEvidence,
    }.get(kind)
    if cls is None:
        raise OrganizationValidationError("Unsupported verification object type.")
    return get_object_or_404(cls.objects.select_related("verification_case"), pk=pk)


def case_serializer(kind):
    return {
        "organization": OrganizationVerificationCaseSerializer,
        "institution": InstitutionVerificationCaseSerializer,
        "legal_entity": LegalEntityVerificationCaseSerializer,
    }[kind]


def evidence_serializer(kind):
    return {
        "organization": OrganizationEvidenceSerializer,
        "institution": InstitutionEvidenceSerializer,
        "legal_entity": LegalEntityEvidenceSerializer,
    }[kind]


@extend_schema(tags=["Verification"])
class VerificationCaseListView(Base):
    serializer_class = OrganizationVerificationCaseSerializer

    def get(self, req, kind, pk):
        case = case_for(kind, pk)
        owner = (
            getattr(case, "organization", None)
            or getattr(case, "institution", None)
            or getattr(case, "legal_entity", None)
        )
        if isinstance(owner, LegalEntity):
            assert_can_view_org(req.user, owner.organization, req)
        elif isinstance(owner, Institution):
            assert_can_view_institution(req.user, owner, req)
        else:
            assert_can_view_org(req.user, owner, req)
        return success_response(
            {
                "case": case_serializer(kind)(case).data,
                "evidence": evidence_serializer(kind)(case.evidence.all(), many=True).data,
            },
            request=req,
        )

    def post(self, req, kind, pk):
        case = case_for(kind, pk)
        evidence = VerificationService().submit_evidence(req.user, case, req.data, context=req)
        return success_response(
            evidence_serializer(kind)(evidence).data,
            status_code=201,
            message="Verification evidence submitted.",
            request=req,
        )


@extend_schema(tags=["Relationships"])
class PublisherLinksView(Base):
    serializer_class = PublisherLinkSerializer

    def get(self, req, organization_pk):
        org = organization_or_404(organization_pk)
        assert_can_view_org(req.user, org, req)
        return paginated(req, publisher_links(org), PublisherLinkSerializer)

    def post(self, req, organization_pk):
        org = organization_or_404(organization_pk)
        link = RelationshipService().link_publisher(
            req.user,
            org,
            req.data.get("publisher_profile") or req.data.get("publisher_id"),
            req.data.get("relationship_type", "content_partner"),
            context=req,
        )
        return success_response(
            PublisherLinkSerializer(link).data,
            status_code=201,
            message="Publisher link created.",
            request=req,
        )


@extend_schema(tags=["Relationships"])
class PublisherLinkDetailView(Base):
    serializer_class = PublisherLinkSerializer

    def delete(self, req, pk):
        link = get_object_or_404(
            OrganizationPublisherLink.objects.select_related("organization"), pk=pk
        )
        link = RelationshipService().revoke_publisher_link(req.user, link, context=req)
        return success_response(
            PublisherLinkSerializer(link).data, message="Publisher link revoked.", request=req
        )


@extend_schema(tags=["Relationships"])
class CreatorAffiliationsView(Base):
    serializer_class = CreatorAffiliationSerializer

    def get(self, req, organization_pk):
        org = organization_or_404(organization_pk)
        assert_can_view_org(req.user, org, req)
        return paginated(req, creator_affiliations(org), CreatorAffiliationSerializer)

    def post(self, req, organization_pk):
        org = organization_or_404(organization_pk)
        item = RelationshipService().affiliate_creator(
            req.user,
            org,
            req.data.get("creator_profile") or req.data.get("creator_id"),
            req.data.get("affiliation_type", "instructor"),
            context=req,
        )
        return success_response(
            CreatorAffiliationSerializer(item).data,
            status_code=201,
            message="Creator affiliation created.",
            request=req,
        )


@extend_schema(tags=["Relationships"])
class CreatorAffiliationDetailView(Base):
    serializer_class = CreatorAffiliationSerializer

    def delete(self, req, pk):
        item = get_object_or_404(
            OrganizationCreatorAffiliation.objects.select_related("organization"), pk=pk
        )
        item = RelationshipService().revoke_creator_affiliation(req.user, item, context=req)
        return success_response(
            CreatorAffiliationSerializer(item).data,
            message="Creator affiliation revoked.",
            request=req,
        )


def require_admin(req, permission):
    if not access.has_permission(req.user, permission, req):
        raise OrganizationPermissionDenied()


@extend_schema(tags=["Admin Organization Review"])
class AdminOrganizationApplicationsView(Base):
    serializer_class = AdminOrganizationApplicationSerializer

    def get(self, req):
        require_admin(req, "organizations.admin.review")
        qs = OrganizationApplication.objects.select_related(
            "applicant_user", "organization"
        ).order_by("-created_at")
        status = req.query_params.get("status")
        if status:
            qs = qs.filter(status=status)
        return paginated(req, qs, AdminOrganizationApplicationSerializer)


@extend_schema(tags=["Admin Organization Review"])
class AdminOrganizationApplicationActionView(Base):
    serializer_class = AdminOrganizationApplicationSerializer

    def post(self, req, pk, action):
        obj = get_object_or_404(OrganizationApplication, pk=pk)
        service = OrganizationApplicationService()
        if action == "assign":
            reviewer = user_by_reference(req.data)
            obj = service.assign_reviewer(req.user, obj, reviewer, context=req)
        elif action == "start-review":
            require_admin(req, "organizations.review")
            obj.status = "in_review"
            obj.assigned_reviewer = obj.assigned_reviewer or req.user
            obj.save(update_fields=("status", "assigned_reviewer", "updated_at"))
        elif action == "request-changes":
            obj = service.request_changes(
                req.user,
                obj,
                reason_code=req.data.get("reason_code", "changes_required"),
                notes=req.data.get("notes", ""),
                context=req,
            )
        elif action == "approve":
            obj = service.approve(
                req.user,
                obj,
                reason_code=req.data.get("reason_code", "approved"),
                notes=req.data.get("notes", ""),
                context=req,
            )
        elif action == "reject":
            obj = service.reject(
                req.user,
                obj,
                reason_code=req.data.get("reason_code", ""),
                notes=req.data.get("notes", ""),
                context=req,
            )
        else:
            raise OrganizationValidationError("Unsupported review action.")
        return success_response(
            AdminOrganizationApplicationSerializer(obj).data,
            message="Organization review action completed.",
            request=req,
        )


@extend_schema(tags=["Admin Institution Review"])
class AdminInstitutionApplicationsView(Base):
    serializer_class = AdminInstitutionApplicationSerializer

    def get(self, req):
        require_admin(req, "institutions.admin.review")
        qs = InstitutionApplication.objects.select_related(
            "applicant_user", "proposed_organization", "institution"
        ).order_by("-created_at")
        status = req.query_params.get("status")
        if status:
            qs = qs.filter(status=status)
        return paginated(req, qs, AdminInstitutionApplicationSerializer)


@extend_schema(tags=["Admin Institution Review"])
class AdminInstitutionApplicationActionView(Base):
    serializer_class = AdminInstitutionApplicationSerializer

    def post(self, req, pk, action):
        obj = get_object_or_404(InstitutionApplication, pk=pk)
        service = InstitutionApplicationService()
        if action == "assign":
            reviewer = user_by_reference(req.data)
            obj = service.assign_reviewer(req.user, obj, reviewer, context=req)
        elif action == "request-changes":
            obj = service.request_changes(
                req.user,
                obj,
                reason_code=req.data.get("reason_code", "changes_required"),
                notes=req.data.get("notes", ""),
                context=req,
            )
        elif action == "approve":
            obj = service.approve(
                req.user,
                obj,
                reason_code=req.data.get("reason_code", "approved"),
                notes=req.data.get("notes", ""),
                context=req,
            )
        elif action == "reject":
            obj = service.reject(
                req.user,
                obj,
                reason_code=req.data.get("reason_code", ""),
                notes=req.data.get("notes", ""),
                context=req,
            )
        elif action == "start-review":
            require_admin(req, "institutions.review")
            obj.status = "in_review"
            obj.save(update_fields=("status", "updated_at"))
        else:
            raise OrganizationValidationError("Unsupported review action.")
        return success_response(
            AdminInstitutionApplicationSerializer(obj).data,
            message="Institution review action completed.",
            request=req,
        )


@extend_schema(tags=["Admin Organization Management"])
class AdminOrganizationListView(Base):
    serializer_class = OrganizationSerializer

    def get(self, req):
        require_admin(req, "organizations.admin.review")
        qs = Organization.objects.select_related("primary_address").order_by("-created_at")
        for key in (
            "operational_status",
            "verification_status",
            "application_status",
            "country_code",
        ):
            if req.query_params.get(key):
                qs = qs.filter(**{key: req.query_params[key]})
        return paginated(req, qs, OrganizationSerializer)


@extend_schema(tags=["Admin Organization Management"])
class AdminOrganizationActionView(Base):
    serializer_class = OrganizationSerializer

    def post(self, req, pk, action):
        obj = organization_or_404(pk)
        service = OrganizationService()
        if action == "suspend":
            obj = service.suspend(
                req.user,
                obj,
                reason_code=req.data.get("reason_code", "manual_suspension"),
                reason=req.data.get("reason", ""),
                context=req,
            )
        elif action == "restore":
            obj = service.restore(req.user, obj, reason=req.data.get("reason", ""), context=req)
        else:
            raise OrganizationValidationError("Unsupported organization action.")
        return success_response(
            OrganizationSerializer(obj).data, message="Organization action completed.", request=req
        )


@extend_schema(tags=["Admin Institution Management"])
class AdminInstitutionListView(Base):
    serializer_class = InstitutionSerializer

    def get(self, req):
        require_admin(req, "institutions.admin.review")
        qs = Institution.objects.select_related("organization", "legal_entity").order_by(
            "-created_at"
        )
        for key in (
            "operational_status",
            "verification_status",
            "application_status",
            "country_code",
        ):
            if req.query_params.get(key):
                qs = qs.filter(**{key: req.query_params[key]})
        return paginated(req, qs, InstitutionSerializer)


@extend_schema(tags=["Admin Institution Management"])
class AdminInstitutionActionView(Base):
    serializer_class = InstitutionSerializer

    def post(self, req, pk, action):
        obj = institution_or_404(pk)
        service = InstitutionService()
        if action == "suspend":
            obj = service.suspend(
                req.user,
                obj,
                reason_code=req.data.get("reason_code", "manual_suspension"),
                reason=req.data.get("reason", ""),
                context=req,
            )
        elif action == "restore":
            obj = service.restore(req.user, obj, reason=req.data.get("reason", ""), context=req)
        else:
            raise OrganizationValidationError("Unsupported institution action.")
        return success_response(
            InstitutionSerializer(obj).data, message="Institution action completed.", request=req
        )


@extend_schema(tags=["Admin Verification"])
class AdminEvidenceActionView(Base):
    serializer_class = OrganizationEvidenceSerializer

    def post(self, req, kind, pk, action):
        evidence = evidence_for(kind, pk)
        decision = {
            "verify": "verified",
            "reject": "rejected",
            "request-changes": "changes_requested",
        }.get(action)
        if not decision:
            raise OrganizationValidationError("Unsupported evidence action.")
        evidence = VerificationService().review_evidence(
            req.user, evidence, decision, reason_code=req.data.get("reason_code", ""), context=req
        )
        return success_response(
            evidence_serializer(kind)(evidence).data,
            message="Verification evidence action completed.",
            request=req,
        )


@extend_schema(tags=["Admin Verification"])
class AdminCaseActionView(Base):
    serializer_class = OrganizationVerificationCaseSerializer

    def post(self, req, kind, pk, action):
        case = case_for(kind, pk)
        decision = {
            "verify": "verified",
            "reject": "rejected",
            "request-changes": "changes_requested",
            "revoke": "revoked",
        }.get(action)
        if not decision:
            raise OrganizationValidationError("Unsupported verification action.")
        case = VerificationService().complete_case(
            req.user,
            case,
            decision,
            reason_code=req.data.get("reason_code", ""),
            notes=req.data.get("notes", ""),
            context=req,
        )
        return success_response(
            case_serializer(kind)(case).data,
            message="Verification case action completed.",
            request=req,
        )


@extend_schema(tags=["Organization Audit"])
class OrganizationAuditView(Base):
    serializer_class = OrganizationAuditEventSerializer

    def get(self, req, pk):
        org = organization_or_404(pk)
        if not access.has_scoped_permission(
            req.user, "organizations.audit.view", "organization", org.id, req
        ) and not access.has_permission(req.user, "organizations.audit.view", req):
            raise OrganizationPermissionDenied()
        qs = org.audit_events.all().order_by("-created_at")
        if req.query_params.get("action"):
            qs = qs.filter(action__icontains=req.query_params["action"])
        pager = StandardResultsPagination()
        page = pager.paginate_queryset(qs, req)
        data = [
            {
                "id": str(x.id),
                "action": x.action,
                "actor": str(x.actor_id or ""),
                "subject_user": str(x.subject_user_id or ""),
                "object_type": x.object_type,
                "object_id": str(x.object_id or ""),
                "previous_state": x.previous_state,
                "new_state": x.new_state,
                "reason_code": x.reason_code,
                "correlation_id": x.correlation_id,
                "created_at": x.created_at,
            }
            for x in page
        ]
        return pager.get_paginated_response(data)


@extend_schema(tags=["Admin Organization Audit"])
class AdminOrganizationAuditView(Base):
    serializer_class = OrganizationSerializer

    def get(self, req):
        require_admin(req, "organizations.audit.view")
        from apps.organizations.models import OrganizationAuditEvent

        qs = OrganizationAuditEvent.objects.all().order_by("-created_at")
        for key in ("organization_id", "institution_id", "actor_id", "action"):
            if req.query_params.get(key):
                qs = qs.filter(**{key.replace("_id", "_id"): req.query_params[key]})
        pager = StandardResultsPagination()
        page = pager.paginate_queryset(qs, req)
        data = [
            {
                "id": str(x.id),
                "action": x.action,
                "organization": str(x.organization_id or ""),
                "institution": str(x.institution_id or ""),
                "branch": str(x.branch_id or ""),
                "actor": str(x.actor_id or ""),
                "subject_user": str(x.subject_user_id or ""),
                "object_type": x.object_type,
                "object_id": str(x.object_id or ""),
                "previous_state": x.previous_state,
                "new_state": x.new_state,
                "reason_code": x.reason_code,
                "correlation_id": x.correlation_id,
                "created_at": x.created_at,
            }
            for x in page
        ]
        return pager.get_paginated_response(data)


@extend_schema(tags=["Module 06 Operations"])
class Module06VerifyView(Base):
    serializer_class = OrganizationSerializer

    def get(self, req):
        require_admin(req, "organizations.admin.review")
        return success_response(HierarchyService().integrity_report(), request=req)


@extend_schema(tags=["Organization Invitations"])
class OrganizationInvitationActionView(Base):
    serializer_class = OrganizationMembershipSerializer

    def post(self, req, action):
        service = OrganizationInvitationService()
        token = req.data.get("token", "")
        if action == "accept":
            membership = service.accept(req.user, token)
            return success_response(
                OrganizationMembershipSerializer(membership).data,
                message="Organization invitation accepted.",
                request=req,
            )
        if action == "decline":
            invitation = service.decline(req.user, token)
            return success_response(
                {"id": invitation.id, "status": invitation.status},
                message="Organization invitation declined.",
                request=req,
            )
        raise OrganizationValidationError("Unsupported organization invitation action.")


@extend_schema(tags=["Institution Invitations"])
class InstitutionInvitationActionView(Base):
    serializer_class = InstitutionMembershipSerializer

    def post(self, req, action):
        service = InstitutionInvitationService()
        token = req.data.get("token", "")
        if action == "accept":
            membership = service.accept(req.user, token)
            return success_response(
                InstitutionMembershipSerializer(membership).data,
                message="Institution invitation accepted.",
                request=req,
            )
        if action == "decline":
            invitation = service.decline(req.user, token)
            return success_response(
                {"id": invitation.id, "status": invitation.status},
                message="Institution invitation declined.",
                request=req,
            )
        raise OrganizationValidationError("Unsupported institution invitation action.")


@extend_schema(tags=["Verification"])
class ObjectVerificationView(Base):
    serializer_class = OrganizationVerificationCaseSerializer

    def owner(self, kind, pk):
        if kind == "organization":
            return organization_or_404(pk)
        if kind == "institution":
            return institution_or_404(pk)
        if kind == "legal_entity":
            return legal_or_404(pk)
        raise OrganizationValidationError("Unsupported verification object type.")

    def assert_access(self, req, owner, kind):
        if kind == "organization":
            assert_can_view_org(req.user, owner, req)
        elif kind == "institution":
            assert_can_view_institution(req.user, owner, req)
        else:
            assert_can_view_org(req.user, owner.organization, req)

    def get(self, req, kind, pk):
        owner = self.owner(kind, pk)
        self.assert_access(req, owner, kind)
        case = VerificationService().get_or_create_open_case(req.user, owner, kind, context=req)
        serializer = case_serializer(kind)
        evidence = evidence_serializer(kind)
        return success_response(
            {
                "case": serializer(case).data,
                "evidence": evidence(case.evidence.all(), many=True).data,
            },
            request=req,
        )

    def post(self, req, kind, pk):
        owner = self.owner(kind, pk)
        self.assert_access(req, owner, kind)
        case = VerificationService().get_or_create_open_case(req.user, owner, kind, context=req)
        evidence = VerificationService().submit_evidence(req.user, case, req.data, context=req)
        return success_response(
            evidence_serializer(kind)(evidence).data,
            status_code=201,
            message="Verification evidence submitted.",
            request=req,
        )

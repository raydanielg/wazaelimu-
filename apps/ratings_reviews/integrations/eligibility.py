from uuid import UUID

from django.utils import timezone

from apps.commerce.models import Order, OrderItem, OrderPaymentReference
from apps.entitlements.integrations.resources import ResourceIntegration as AvailabilityIntegration
from apps.entitlements.models import Entitlement
from apps.entitlements.services.access import EntitlementAccessService
from apps.payments.models import PaymentAttempt
from apps.ratings_reviews.services.policy import RatingPolicy
from apps.resources.models import Resource


class RatingEligibilityService:
    def __init__(self, *, access=None, resources=None, policy=None):
        self.access = access or EntitlementAccessService()
        self.resources = resources or AvailabilityIntegration()
        self.policy = policy or RatingPolicy()

    def check(self, *, user, resource_id):
        resource = (
            Resource.objects.select_related("current_published_version")
            .filter(pk=resource_id)
            .first()
        )
        if resource is None:
            return {"allowed": False, "reason_code": "RESOURCE_NOT_FOUND"}
        version_id = resource.current_published_version_id
        availability = self.resources.availability(resource_id, version_id)
        if not availability["available"]:
            return {"allowed": False, "reason_code": "RESOURCE_NOT_AVAILABLE"}

        access_decision = None
        for access_type in ("read", "stream"):
            candidate = self.access.check_access(
                user=user,
                resource_id=resource_id,
                resource_version_id=version_id,
                access_type=access_type,
            )
            if candidate["allowed"]:
                access_decision = candidate
                break
        if access_decision is None:
            return {"allowed": False, "reason_code": "ELIGIBLE_ACCESS_REQUIRED"}

        entitlement = Entitlement.objects.filter(
            pk=access_decision["entitlement_id"],
            owner=user,
            resource_id=resource_id,
            status="active",
        ).first()
        if entitlement is None:
            return {"allowed": False, "reason_code": "ELIGIBLE_ACCESS_REQUIRED"}
        if entitlement.grant_source not in self.policy.eligible_grant_sources():
            return {"allowed": False, "reason_code": "ELIGIBLE_GRANT_SOURCE_REQUIRED"}

        evidence = self._trusted_evidence(entitlement=entitlement, user=user, resource_id=resource_id)
        if evidence is None:
            return {"allowed": False, "reason_code": "QUALIFYING_INTERACTION_NOT_CONFIRMED"}
        return {
            "allowed": True,
            "reason_code": "ELIGIBLE",
            "eligibility_type": self.policy.GRANT_SOURCE_ELIGIBILITY[entitlement.grant_source],
            "entitlement_reference": entitlement.pk,
            "source_order_item_reference": evidence if isinstance(evidence, UUID) else None,
            "resource_version_id": version_id,
            "policy_version": self.policy.VERSION,
            "checked_at": timezone.now(),
        }

    @staticmethod
    def _trusted_evidence(*, entitlement, user, resource_id):
        if entitlement.grant_source == "purchase":
            order = Order.objects.filter(
                pk=entitlement.source_order_id,
                customer=user,
                paid_at__isnull=False,
            ).first()
            if order is None:
                return None
            item = OrderItem.objects.filter(
                pk=entitlement.source_order_item_id,
                order=order,
                resource_reference=resource_id,
                line_type="resource",
            ).first()
            if item is None:
                return None
            attempt = PaymentAttempt.objects.filter(
                public_reference=entitlement.source_payment_attempt_reference,
                order_reference=order.order_reference,
                customer_reference=user.pk,
                status="captured",
                captured_at__isnull=False,
                amount=order.total_amount,
                currency=order.currency,
            ).first()
            commerce_capture = OrderPaymentReference.objects.filter(
                order=order,
                payment_attempt_reference=entitlement.source_payment_attempt_reference,
                reference_status="captured",
            ).exists()
            return item.pk if attempt and commerce_capture else None
        if entitlement.grant_source in {
            "institutional_license",
            "approved_free_access",
            "authorized_manual_grant",
            "replacement_entitlement",
        }:
            return True
        return None

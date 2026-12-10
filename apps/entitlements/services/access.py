from django.db import transaction
from django.utils import timezone

from apps.entitlements.integrations.audit import EntitlementAuditAdapter
from apps.entitlements.integrations.resources import ResourceIntegration
from apps.entitlements.models import Entitlement
from apps.entitlements.services.configuration import EntitlementConfiguration


def decision(allowed, reason_code, *, user_id=None, resource_id=None, **extra):
    return {
        "allowed": allowed,
        "reason_code": reason_code,
        "entitlement_id": str(extra.get("entitlement_id") or "") or None,
        "resource_id": str(resource_id) if resource_id else None,
        "resource_version_id": str(extra.get("resource_version_id") or "") or None,
        "authorized_access_type": extra.get("access_type") if allowed else None,
        "valid_until": extra.get("valid_until"),
        "scope_type": extra.get("scope_type"),
        "policy_version": str(extra.get("policy_version") or "1"),
        "decision_timestamp": timezone.now().isoformat(),
        "user_id": str(user_id) if user_id else None,
    }


class EntitlementPolicyService:
    def __init__(self, *, configuration=None, resources=None):
        self.configuration = configuration or EntitlementConfiguration()
        self.resources = resources or ResourceIntegration()

    def evaluate(
        self,
        *,
        user,
        resource_id,
        access_type,
        resource_version_id=None,
        scope_type="account",
        scope_reference_id=None,
    ):
        now = timezone.now()
        user_id = getattr(user, "pk", None)
        if (
            not user
            or not getattr(user, "is_authenticated", False)
            or not getattr(user, "is_active", False)
            or getattr(user, "account_status", "active") != "active"
        ):
            return decision(False, "AUTHENTICATION_REQUIRED", resource_id=resource_id)
        if access_type not in {"read", "stream", "download", "embed", "institutional"}:
            return decision(
                False, "ACCESS_TYPE_NOT_ALLOWED", user_id=user_id, resource_id=resource_id
            )
        if access_type == "institutional":
            return decision(False, "SCOPE_MISMATCH", user_id=user_id, resource_id=resource_id)
        if not self.configuration.enabled_for(user_id):
            return decision(
                False, "POLICY_RESTRICTION", user_id=user_id, resource_id=resource_id
            )
        if scope_type != "account" or str(scope_reference_id or user_id) != str(user_id):
            return decision(False, "SCOPE_MISMATCH", user_id=user_id, resource_id=resource_id)

        candidates = Entitlement.objects.select_for_update().filter(
            owner_id=user_id,
            resource_id=resource_id,
            scope_type="account",
            scope_reference_id=user_id,
        ).prefetch_related("permissions")
        matching = None
        denied_status = "ENTITLEMENT_NOT_FOUND"
        for entitlement in candidates.order_by("-granted_at"):
            if resource_version_id and entitlement.resource_version_id and (
                str(entitlement.resource_version_id) != str(resource_version_id)
            ):
                denied_status = "RESOURCE_VERSION_NOT_LICENSED"
                continue
            if entitlement.status == "suspended":
                denied_status = "ENTITLEMENT_SUSPENDED"
                continue
            if entitlement.status in {"revoked", "refunded"}:
                denied_status = "ENTITLEMENT_REVOKED"
                continue
            if entitlement.status == "expired" or (
                entitlement.valid_until and entitlement.valid_until <= now
            ):
                denied_status = "ENTITLEMENT_EXPIRED"
                continue
            if entitlement.valid_from > now:
                denied_status = "ENTITLEMENT_NOT_YET_VALID"
                continue
            if entitlement.status != "active":
                continue
            if not entitlement.permissions.filter(
                access_type=access_type, enabled=True
            ).exists():
                denied_status = "ACCESS_TYPE_NOT_ALLOWED"
                continue
            matching = entitlement
            break
        if matching is None:
            return decision(
                False, denied_status, user_id=user_id, resource_id=resource_id
            )

        effective_version_id = resource_version_id or matching.resource_version_id
        availability = self.resources.availability(resource_id, effective_version_id)
        if not availability["exists"] or not availability["available"]:
            reason = (
                "RESOURCE_VERSION_NOT_LICENSED"
                if availability.get("version_status") == "missing"
                else "RESOURCE_NOT_AVAILABLE"
            )
            return decision(
                False,
                reason,
                user_id=user_id,
                resource_id=resource_id,
                entitlement_id=matching.pk,
                resource_version_id=effective_version_id,
                valid_until=matching.valid_until.isoformat() if matching.valid_until else None,
                scope_type=matching.scope_type,
                policy_version=matching.policy_version,
            )
        return decision(
            True,
            "ALLOWED",
            user_id=user_id,
            resource_id=resource_id,
            entitlement_id=matching.pk,
            resource_version_id=effective_version_id,
            access_type=access_type,
            valid_until=matching.valid_until.isoformat() if matching.valid_until else None,
            scope_type=matching.scope_type,
            policy_version=matching.policy_version,
        )


class EntitlementAccessService:
    def __init__(self, *, policy=None, audit=None):
        self.policy = policy or EntitlementPolicyService()
        self.audit = audit or EntitlementAuditAdapter()

    def check_access(self, **kwargs):
        with transaction.atomic():
            result = self.policy.evaluate(**kwargs)
        if not result["allowed"]:
            self.audit.record(
                action="entitlements.access.denied",
                object_type="resource_access",
                object_id=result.get("resource_id") or "unknown",
                actor=kwargs.get("user"),
                metadata={
                    "reason_code": result["reason_code"],
                    "access_type": kwargs.get("access_type", ""),
                    "resource_version_id": result.get("resource_version_id"),
                },
            )
        return result

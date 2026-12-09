from django.db import transaction
from django.utils import timezone

from apps.core.exceptions import SettingNotFoundError
from apps.core.middleware.request_context_middleware import get_correlation_id
from apps.core.models import PlatformPolicy, PlatformPolicyRevision
from apps.core.services.audit_service import ConfigurationAuditService
from apps.core.validators.policy_validators import validate_policy_configuration


class PolicyService:
    def __init__(self, audit_service=None):
        self.audit = audit_service or ConfigurationAuditService()

    def get_policy(self, key):
        try:
            return PlatformPolicy.objects.get(key=key)
        except PlatformPolicy.DoesNotExist as exc:
            raise SettingNotFoundError("Policy not found.", details={"key": key}) from exc

    def evaluate_policy(self, key, context=None):
        policy = self.get_policy(key)
        now = timezone.now()
        if not policy.is_active:
            return {"active": False, "configuration": {}}
        if policy.effective_from and now < policy.effective_from:
            return {"active": False, "configuration": {}, "reason": "not_yet_effective"}
        if policy.effective_until and now > policy.effective_until:
            return {"active": False, "configuration": {}, "reason": "expired"}
        return {"active": True, "configuration": policy.configuration, "version": policy.version}

    def validate_policy_configuration(self, key, configuration):
        policy_type = key
        try:
            policy_type = self.get_policy(key).policy_type
        except SettingNotFoundError:
            policy_type = key.rsplit(".", 1)[-1]
        return validate_policy_configuration(policy_type, configuration)

    def create_or_update_policy(self, data, actor=None, reason=""):
        configuration = validate_policy_configuration(
            data["policy_type"], data.get("configuration", {})
        )
        with transaction.atomic():
            policy = PlatformPolicy.objects.filter(key=data["key"]).select_for_update().first()
            if policy is None:
                policy = PlatformPolicy.objects.create(
                    key=data["key"],
                    name=data["name"],
                    description=data.get("description", ""),
                    policy_type=data["policy_type"],
                    configuration=configuration,
                    is_active=data.get("is_active", True),
                    effective_from=data.get("effective_from"),
                    effective_until=data.get("effective_until"),
                )
                previous = {}
            else:
                previous = policy.configuration
                for field in (
                    "name",
                    "description",
                    "policy_type",
                    "is_active",
                    "effective_from",
                    "effective_until",
                ):
                    if field in data:
                        setattr(policy, field, data[field])
                policy.configuration = configuration
                policy.version += 1
                policy.save()
            PlatformPolicyRevision.objects.create(
                policy=policy,
                version=policy.version,
                previous_configuration=previous,
                new_configuration=configuration,
                change_reason=reason or data.get("change_reason", ""),
                actor=actor if getattr(actor, "is_authenticated", False) else None,
                correlation_id=get_correlation_id() or "",
            )
            self.audit.record(
                action="policy.created" if policy.version == 1 else "policy.updated",
                object_type="platform_policy",
                object_id=policy.id,
                actor=actor,
                metadata={"key": policy.key, "version": policy.version},
            )
        return policy

    def update_policy(self, key, configuration, actor=None, reason=""):
        policy = self.get_policy(key)
        data = {
            "key": policy.key,
            "name": policy.name,
            "description": policy.description,
            "policy_type": policy.policy_type,
            "configuration": configuration,
            "is_active": policy.is_active,
            "effective_from": policy.effective_from,
            "effective_until": policy.effective_until,
        }
        return self.create_or_update_policy(data, actor=actor, reason=reason)

    def get_policy_history(self, key):
        return self.get_policy(key).revisions.select_related("actor").order_by("-created_at")

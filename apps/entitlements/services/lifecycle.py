import uuid

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.common.exceptions import DomainError
from apps.entitlements.integrations.audit import EntitlementAuditAdapter
from apps.entitlements.models import (
    Entitlement,
    EntitlementEvent,
    EntitlementEventInbox,
    EntitlementIntegrationException,
    EntitlementOutboxEvent,
    LibraryEntry,
)

_ACTIONS = {
    "suspend": ("active", "suspended", "entitlement.suspended"),
    "restore": ("suspended", "active", "entitlement.restored"),
    "revoke": (("active", "suspended"), "revoked", "entitlement.revoked"),
    "expire": (("active", "suspended"), "expired", "entitlement.expired"),
    "refund": (("active", "suspended"), "refunded", "entitlement.refunded"),
}


class EntitlementLifecycleService:
    def __init__(self, *, audit=None):
        self.audit = audit or EntitlementAuditAdapter()

    @transaction.atomic
    def transition(
        self,
        *,
        entitlement_id,
        action,
        actor=None,
        reason_code,
        reason,
        source_event_id=None,
        correlation_id="",
    ):
        if action not in _ACTIONS:
            raise DomainError("Entitlement action is invalid.", code="INVALID_ENTITLEMENT_ACTION")
        if not reason_code or not reason or not reason.strip():
            raise DomainError(
                "A reason code and explanation are required.",
                code="ENTITLEMENT_REASON_REQUIRED",
            )
        entitlement = Entitlement.objects.select_for_update().filter(pk=entitlement_id).first()
        if entitlement is None:
            raise DomainError("Entitlement was not found.", code="NOT_FOUND", status_code=404)
        allowed_from, new_status, event_type = _ACTIONS[action]
        allowed_from = (allowed_from,) if isinstance(allowed_from, str) else allowed_from
        if action == "restore" and entitlement.valid_until and entitlement.valid_until <= timezone.now():
            raise DomainError(
                "An expired entitlement cannot be restored.",
                code="ENTITLEMENT_EXPIRED",
                status_code=409,
            )
        if entitlement.status == new_status:
            return entitlement
        if entitlement.status not in allowed_from:
            raise DomainError(
                "Entitlement cannot transition from its current state.",
                code="ENTITLEMENT_STATE_CONFLICT",
                status_code=409,
            )
        now = timezone.now()
        previous_status = entitlement.status
        entitlement.status = new_status
        fields = ["status", "updated_at"]
        if new_status == "suspended":
            entitlement.suspended_at = now
            fields.append("suspended_at")
        elif new_status == "active":
            entitlement.activated_at = now
            entitlement.suspended_at = None
            fields.extend(("activated_at", "suspended_at"))
        elif new_status == "revoked":
            entitlement.revoked_at = now
            fields.append("revoked_at")
        elif new_status == "expired":
            entitlement.expired_at = now
            fields.append("expired_at")
        elif new_status == "refunded":
            entitlement.refunded_at = now
            fields.append("refunded_at")
        entitlement.save(update_fields=fields)
        actor_id = getattr(actor, "pk", None)
        event = EntitlementEvent.objects.create(
            entitlement=entitlement,
            event_type=event_type,
            previous_status=previous_status,
            new_status=new_status,
            actor_type="user" if actor_id else "system",
            actor_id=actor_id,
            reason_code=reason_code[:80],
            reason=reason.strip()[:500],
            source_event_id=source_event_id,
            correlation_id=correlation_id or getattr(actor, "correlation_id", "") or "",
            metadata={},
        )
        LibraryEntry.objects.filter(entitlement=entitlement).update(
            access_status=new_status, last_synced_at=now
        )
        event_id = uuid.uuid4()
        payload = {
            "event_id": str(event_id),
            "event_type": event_type,
            "schema_version": 1,
            "entitlement_id": str(entitlement.pk),
            "owner_user_id": str(entitlement.owner_id),
            "resource_id": str(entitlement.resource_id),
            "resource_version_id": str(entitlement.resource_version_id or ""),
            "status": new_status,
            "reason_code": reason_code[:80],
            "reason": reason.strip()[:500],
            "occurred_at": now.isoformat(),
            "correlation_id": event.correlation_id,
        }
        EntitlementOutboxEvent.objects.get_or_create(
            idempotency_key=f"entitlement-event:{event.pk}",
            defaults={
                "event_id": event_id,
                "event_type": event_type,
                "aggregate_reference": str(entitlement.pk),
                "correlation_id": event.correlation_id,
                "payload": payload,
                "available_at": now,
            },
        )
        self.audit.record(
            action=event_type,
            object_type="entitlement",
            object_id=entitlement.pk,
            actor=actor,
            metadata={"reason_code": reason_code[:80], "status": new_status},
        )
        return entitlement

    def expire_due(self, *, limit=500):
        now = timezone.now()
        ids = list(
            Entitlement.objects.filter(
                status="active", valid_until__isnull=False, valid_until__lte=now
            )
            .order_by("valid_until")
            .values_list("pk", flat=True)[:limit]
        )
        expired = 0
        for entitlement_id in ids:
            try:
                self.transition(
                    entitlement_id=entitlement_id,
                    action="expire",
                    reason_code="validity_period_elapsed",
                    reason="Configured entitlement validity period elapsed.",
                )
            except DomainError:
                continue
            expired += 1
        return expired


class EntitlementRefundService:
    def __init__(self, *, payments=None, configuration=None, lifecycle=None):
        from apps.entitlements.integrations.payments import PaymentsIntegration
        from apps.entitlements.services.configuration import EntitlementConfiguration

        self.payments = payments or PaymentsIntegration()
        self.configuration = configuration or EntitlementConfiguration()
        self.lifecycle = lifecycle or EntitlementLifecycleService()

    def process_payment_event(self, event_id):
        outbox, refund = self.payments.load_refund(event_id)
        from apps.entitlements.services.grants import _digest

        payload_hash = _digest(outbox.payload)
        inbox, created = EntitlementEventInbox.objects.get_or_create(
            source_module="payments",
            source_event_id=outbox.event_id,
            defaults={
                "event_type": outbox.event_type,
                "payload_hash": payload_hash,
                "correlation_id": outbox.correlation_id,
                "safe_metadata": {
                    "refund_reference": refund.refund_reference,
                    "order_reference": refund.order_reference,
                    "amount": str(refund.completed_amount),
                    "currency": refund.currency,
                },
            },
        )
        if not created and inbox.payload_hash != payload_hash:
            EntitlementEventInbox.objects.filter(pk=inbox.pk).update(
                processing_status="integrity_conflict",
                failure_code="SOURCE_EVENT_PAYLOAD_CONFLICT",
            )
            EntitlementIntegrationException.objects.get_or_create(
                source_module="payments",
                source_event_id=outbox.event_id,
                exception_type="duplicate_event_payload_conflict",
                status="open",
                defaults={
                    "safe_details": {
                        "original_payload_hash": inbox.payload_hash,
                        "conflicting_payload_hash": payload_hash,
                    }
                },
            )
            return {"processing_status": "integrity_conflict"}
        if inbox.processing_status in {"processed", "integrity_conflict", "rejected"}:
            return {"processing_status": inbox.processing_status}

        try:
            with transaction.atomic():
                inbox = EntitlementEventInbox.objects.select_for_update().get(pk=inbox.pk)
                policy, _ = self.configuration.refund_access_policy()
                entitlements = list(
                    Entitlement.objects.select_for_update().filter(
                        source_order_reference=refund.order_reference,
                        source_payment_attempt_reference=refund.payment_attempt.public_reference,
                    )
                )
                if not entitlements:
                    EntitlementIntegrationException.objects.get_or_create(
                        source_module="payments",
                        source_event_id=outbox.event_id,
                        exception_type="refund_entitlement_mapping_missing",
                        status="open",
                        defaults={
                            "safe_details": {
                                "refund_reference": refund.refund_reference,
                                "order_reference": refund.order_reference,
                            }
                        },
                    )
                    inbox.processing_status = "processed"
                    inbox.processed_at = timezone.now()
                    inbox.save(update_fields=("processing_status", "processed_at"))
                    return {"processing_status": "processed", "access_changed": False}
                if policy == "manual_review" or policy == "partial_revoke":
                    EntitlementIntegrationException.objects.create(
                        source_module="payments",
                        source_event_id=outbox.event_id,
                        exception_type="refund_policy_requires_review",
                        safe_details={
                            "refund_reference": refund.refund_reference,
                            "policy": policy,
                            "entitlement_count": len(entitlements),
                        },
                    )
                    inbox.processing_status = "processed"
                    inbox.processed_at = timezone.now()
                    inbox.failure_code = ""
                    inbox.save(
                        update_fields=("processing_status", "processed_at", "failure_code")
                    )
                    return {"processing_status": "processed", "access_changed": False}
                order_amount = self._order_total(
                    refund.order_reference, refund.payment_attempt.customer_reference
                )
                if order_amount is None:
                    EntitlementIntegrationException.objects.get_or_create(
                        source_module="payments",
                        source_event_id=outbox.event_id,
                        exception_type="refund_order_mapping_missing",
                        status="open",
                        defaults={
                            "safe_details": {
                                "refund_reference": refund.refund_reference,
                                "order_reference": refund.order_reference,
                            }
                        },
                    )
                    inbox.processing_status = "processed"
                    inbox.processed_at = timezone.now()
                    inbox.save(update_fields=("processing_status", "processed_at"))
                    return {"processing_status": "processed", "access_changed": False}
                if policy == "revoke" and refund.completed_amount != order_amount:
                    EntitlementIntegrationException.objects.create(
                        source_module="payments",
                        source_event_id=outbox.event_id,
                        exception_type="partial_refund_unmapped",
                        safe_details={
                            "refund_reference": refund.refund_reference,
                            "refund_amount": str(refund.completed_amount),
                            "order_amount": str(order_amount),
                        },
                    )
                    inbox.processing_status = "processed"
                    inbox.processed_at = timezone.now()
                    inbox.save(update_fields=("processing_status", "processed_at"))
                    return {"processing_status": "processed", "access_changed": False}
                changed = 0
                if policy == "revoke":
                    for entitlement in entitlements:
                        if entitlement.status in {"active", "suspended"}:
                            self.lifecycle.transition(
                                entitlement_id=entitlement.pk,
                                action="refund",
                                reason_code="confirmed_full_refund",
                                reason="Access changed by configured confirmed-refund policy.",
                                source_event_id=outbox.event_id,
                                correlation_id=outbox.correlation_id,
                            )
                            changed += 1
                elif policy == "retain":
                    for entitlement in entitlements:
                        history, created_event = EntitlementEvent.objects.get_or_create(
                            entitlement=entitlement,
                            event_type="entitlement.refund_access_retained",
                            source_event_id=outbox.event_id,
                            defaults={
                                "previous_status": entitlement.status,
                                "new_status": entitlement.status,
                                "actor_type": "payments",
                                "reason_code": "configured_retain_access_policy",
                                "correlation_id": outbox.correlation_id,
                                "metadata": {"refund_reference": refund.refund_reference},
                            },
                        )
                        if created_event:
                            event_id_value = uuid.uuid5(
                                uuid.NAMESPACE_URL,
                                f"entitlement-refund-retained:{entitlement.pk}:{outbox.event_id}",
                            )
                            EntitlementOutboxEvent.objects.get_or_create(
                                idempotency_key=f"entitlement-refund-retained:{history.pk}",
                                defaults={
                                    "event_id": event_id_value,
                                    "event_type": history.event_type,
                                    "aggregate_reference": str(entitlement.pk),
                                    "correlation_id": outbox.correlation_id,
                                    "payload": {
                                        "event_id": str(event_id_value),
                                        "event_type": history.event_type,
                                        "entitlement_id": str(entitlement.pk),
                                        "status": entitlement.status,
                                        "refund_reference": refund.refund_reference,
                                        "correlation_id": outbox.correlation_id,
                                    },
                                    "available_at": timezone.now(),
                                },
                            )
                inbox.processing_status = "processed"
                inbox.processed_at = timezone.now()
                inbox.save(update_fields=("processing_status", "processed_at"))
                return {"processing_status": "processed", "access_changed": bool(changed)}
        except DomainError as exc:
            EntitlementEventInbox.objects.filter(pk=inbox.pk).update(
                processing_status="failed",
                failure_code=exc.code,
                retry_count=F("retry_count") + 1,
            )
            EntitlementIntegrationException.objects.create(
                source_module="payments",
                source_event_id=outbox.event_id,
                exception_type=exc.code.lower()[:60],
                safe_details={"refund_reference": refund.refund_reference},
            )
            return {"processing_status": "failed", "failure_code": exc.code}

    @staticmethod
    def _order_total(order_reference, customer_reference):
        from apps.commerce.models import Order

        order = Order.objects.filter(
            order_reference=order_reference,
            customer_id=customer_reference,
            status__in=("paid", "partially_refunded", "refunded"),
        ).first()
        return order.total_amount if order else None


class ResourceRestrictionService:
    EVENT_TYPES = {
        "resource.suspended",
        "resource.archived",
        "resource.restored_from_moderation",
        "resource.published",
    }

    def __init__(self, *, resources=None):
        from apps.entitlements.integrations.resources import ResourceIntegration

        self.resources = resources or ResourceIntegration()

    def process_resource_event(self, event_id):
        from apps.resources.models import ResourceEvent

        event = ResourceEvent.objects.filter(event_id=event_id).first()
        if event is None or event.event_type not in self.EVENT_TYPES:
            return {"processing_status": "rejected"}
        from apps.entitlements.services.grants import _digest

        payload = {
            "event_id": str(event.event_id),
            "event_type": event.event_type,
            "resource_id": str(event.resource_id or ""),
            "resource_version_id": str(event.resource_version_id or ""),
            "payload": event.payload,
        }
        inbox, created = EntitlementEventInbox.objects.get_or_create(
            source_module="resources",
            source_event_id=event.event_id,
            defaults={
                "event_type": event.event_type,
                "payload_hash": _digest(payload),
                "correlation_id": event.correlation_id,
                "safe_metadata": {
                    "resource_id": str(event.resource_id or ""),
                    "resource_version_id": str(event.resource_version_id or ""),
                },
            },
        )
        if not created and inbox.payload_hash != _digest(payload):
            EntitlementEventInbox.objects.filter(pk=inbox.pk).update(
                processing_status="integrity_conflict",
                failure_code="SOURCE_EVENT_PAYLOAD_CONFLICT",
            )
            EntitlementIntegrationException.objects.get_or_create(
                source_module="resources",
                source_event_id=event.event_id,
                exception_type="duplicate_event_payload_conflict",
                status="open",
                defaults={"safe_details": {"resource_id": str(event.resource_id or "")}},
            )
            return {"processing_status": "integrity_conflict"}
        if not created and inbox.processing_status in {
            "processed",
            "integrity_conflict",
            "rejected",
        }:
            return {"processing_status": inbox.processing_status}
        with transaction.atomic():
            inbox = EntitlementEventInbox.objects.select_for_update().get(pk=inbox.pk)
            entries = LibraryEntry.objects.filter(resource_id=event.resource_id).select_related(
                "entitlement"
            )
            now = timezone.now()
            for entry in entries:
                availability = self.resources.availability(
                    entry.resource_id, entry.resource_version_id
                )
                entry.resource_visibility_status = availability["visibility_status"]
                entry.resource_lifecycle_status = availability["lifecycle_status"]
                entry.last_synced_at = now
                entry.save(
                    update_fields=(
                        "resource_visibility_status",
                        "resource_lifecycle_status",
                        "last_synced_at",
                    )
                )
                kind = (
                    "resource.restricted"
                    if not availability["available"]
                    else "resource.restored"
                )
                EntitlementEvent.objects.get_or_create(
                    entitlement=entry.entitlement,
                    event_type=kind,
                    source_event_id=event.event_id,
                    defaults={
                        "previous_status": entry.entitlement.status,
                        "new_status": entry.entitlement.status,
                        "actor_type": "resources",
                        "reason_code": event.event_type[:80],
                        "correlation_id": event.correlation_id,
                        "metadata": {"resource_id": str(event.resource_id)},
                    },
                )
                EntitlementOutboxEvent.objects.get_or_create(
                    idempotency_key=f"library-resource-event:{entry.pk}:{event.event_id}",
                    defaults={
                        "event_type": "library.entry.restricted"
                        if not availability["available"]
                        else "library.entry.updated",
                        "aggregate_reference": str(entry.pk),
                        "correlation_id": event.correlation_id,
                        "payload": {
                            "event_id": str(uuid.uuid5(
                                uuid.NAMESPACE_URL, f"library-event:{entry.pk}:{event.event_id}"
                            )),
                            "event_type": "library.entry.restricted"
                            if not availability["available"]
                            else "library.entry.updated",
                            "library_entry_id": str(entry.pk),
                            "resource_id": str(event.resource_id),
                            "availability": availability["visibility_status"],
                            "correlation_id": event.correlation_id,
                        },
                        "available_at": now,
                    },
                )
            inbox.processing_status = "processed"
            inbox.processed_at = now
            inbox.save(update_fields=("processing_status", "processed_at"))
        return {"processing_status": "processed", "library_entries_updated": entries.count()}

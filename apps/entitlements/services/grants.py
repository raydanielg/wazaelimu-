import hashlib
import json
import uuid
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from apps.common.exceptions import DomainError
from apps.entitlements.integrations.audit import EntitlementAuditAdapter
from apps.entitlements.integrations.commerce import CommerceIntegration
from apps.entitlements.integrations.payments import PaymentsIntegration
from apps.entitlements.integrations.resources import ResourceIntegration
from apps.entitlements.models import (
    Entitlement,
    EntitlementEvent,
    EntitlementEventInbox,
    EntitlementIntegrationException,
    EntitlementOutboxEvent,
    EntitlementPermission,
)
from apps.entitlements.services.configuration import EntitlementConfiguration
from apps.entitlements.services.library import LibraryProjectionService


def _digest(payload):
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


class EntitlementGrantService:
    def __init__(
        self,
        *,
        payments=None,
        commerce=None,
        resources=None,
        configuration=None,
        projector=None,
        audit=None,
    ):
        self.payments = payments or PaymentsIntegration()
        self.commerce = commerce or CommerceIntegration()
        self.resources = resources or ResourceIntegration()
        self.configuration = configuration or EntitlementConfiguration()
        self.projector = projector or LibraryProjectionService(resources=self.resources)
        self.audit = audit or EntitlementAuditAdapter()

    def process_payment_event(self, event_id):
        outbox = self.payments.get_capture_outbox(event_id)
        payload = outbox.payload
        digest = _digest(payload)
        inbox, created = EntitlementEventInbox.objects.get_or_create(
            source_module="payments",
            source_event_id=outbox.event_id,
            defaults={
                "event_type": outbox.event_type,
                "payload_hash": digest,
                "correlation_id": outbox.correlation_id,
                "safe_metadata": {
                    "order_reference": payload.get("order_reference", ""),
                    "customer_reference": payload.get("customer_reference", ""),
                    "amount": payload.get("amount", ""),
                    "currency": payload.get("currency", ""),
                },
            },
        )
        if not created and inbox.payload_hash != digest:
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
                        "conflicting_payload_hash": digest,
                    }
                },
            )
            return {"processing_status": "integrity_conflict", "entitlement_ids": []}
        if inbox.processing_status in {"processed", "integrity_conflict", "rejected"}:
            return {"processing_status": inbox.processing_status, "entitlement_ids": []}
        if not self.configuration.enabled_for(payload.get("customer_reference")):
            return {"processing_status": "policy_disabled", "entitlement_ids": []}
        try:
            self.payments.validate_capture(outbox)
        except DomainError as exc:
            self._reject_unverified_event(inbox, outbox, exc.code)
            return {
                "processing_status": "rejected",
                "failure_code": exc.code,
                "entitlement_ids": [],
            }

        try:
            with transaction.atomic():
                inbox = EntitlementEventInbox.objects.select_for_update().get(pk=inbox.pk)
                if inbox.processing_status in {"processed", "integrity_conflict", "rejected"}:
                    return {"processing_status": inbox.processing_status, "entitlement_ids": []}
                outbox = self.payments.validate_capture(outbox, for_update=True)
                payload = outbox.payload
                if _digest(payload) != inbox.payload_hash:
                    raise DomainError(
                        "Payment source event changed while being processed.",
                        code="SOURCE_EVENT_PAYLOAD_CONFLICT",
                        status_code=409,
                    )
                order, items = self.commerce.resolve_paid_order(payload, for_update=True)
                user = order.customer
                if str(user.pk) != str(payload.get("customer_reference")):
                    raise DomainError(
                        "Order owner does not match the verified payment.",
                        code="ENTITLEMENT_ORDER_MISMATCH",
                        status_code=409,
                    )
                access_types, policy_version = self.configuration.purchase_access_types()
                validity_days = self.configuration.validity_days()
                now = timezone.now()
                occurred_at = timezone.datetime.fromisoformat(
                    str(payload["occurred_at"]).replace("Z", "+00:00")
                )
                if timezone.is_naive(occurred_at):
                    raise DomainError(
                        "Payment event timestamp must be timezone-aware.",
                        code="INVALID_PAYMENT_EVENT",
                    )
                valid_until = (
                    occurred_at + timedelta(days=validity_days)
                    if validity_days is not None
                    else None
                )
                snapshots = []
                for item in items:
                    snapshot = self.commerce.resource_item_snapshot(item)
                    resource = self.resources.availability(
                        snapshot["resource_id"], snapshot["resource_version_id"]
                    )
                    if (
                        not snapshot["resource_version_id"]
                        or not resource["exists"]
                        or resource["version_status"] == "missing"
                    ):
                        raise DomainError(
                            "Order item resource/version reference is invalid.",
                            code="ENTITLEMENT_RESOURCE_MAPPING_INVALID",
                            status_code=409,
                            details={"line_reference": item.line_reference},
                        )
                    snapshots.append((item, snapshot, resource))

                entitlement_ids = []
                for item, snapshot, _resource in snapshots:
                    entitlement, created_grant = Entitlement.objects.get_or_create(
                        source_order_item_id=item.pk,
                        resource_id=snapshot["resource_id"],
                        scope_type="account",
                        scope_reference_id=user.pk,
                        defaults={
                            "owner": user,
                            "resource_version_id": snapshot["resource_version_id"],
                            "source_order_id": order.pk,
                            "source_order_reference": order.order_reference,
                            "source_order_item_reference": item.line_reference,
                            "source_payment_attempt_reference": payload[
                                "payment_attempt_reference"
                            ],
                            "grant_source": "purchase",
                            "status": "active",
                            "valid_from": occurred_at,
                            "valid_until": valid_until,
                            "granted_at": occurred_at,
                            "activated_at": occurred_at,
                            "policy_version": policy_version,
                        },
                    )
                    if (
                        entitlement.owner_id != user.pk
                        or entitlement.source_order_id != order.pk
                        or entitlement.source_payment_attempt_reference
                        != payload["payment_attempt_reference"]
                    ):
                        raise DomainError(
                            "Existing grant conflicts with the confirmed purchase.",
                            code="ENTITLEMENT_GRANT_CONFLICT",
                            status_code=409,
                        )
                    if created_grant:
                        EntitlementPermission.objects.bulk_create(
                            [
                                EntitlementPermission(
                                    entitlement=entitlement,
                                    access_type=access_type,
                                    enabled=True,
                                )
                                for access_type in access_types
                            ]
                        )
                        EntitlementEvent.objects.create(
                            entitlement=entitlement,
                            event_type="entitlement.granted",
                            new_status="active",
                            actor_type="payments",
                            reason_code="verified_payment_capture",
                            source_event_id=outbox.event_id,
                            correlation_id=outbox.correlation_id,
                            metadata={
                                "order_reference": order.order_reference,
                                "order_item_reference": item.line_reference,
                                "resource_id": str(snapshot["resource_id"]),
                            },
                        )
                        self.projector.sync_entitlement(
                            entitlement,
                            order_item=item,
                            title=snapshot["resource_title"],
                            creator_name=item.creator_display_name_snapshot,
                            resource_format=snapshot["resource_format"],
                        )
                        self._emit_granted(entitlement, payload, item, access_types)
                        self.audit.record(
                            action="entitlements.granted",
                            object_type="entitlement",
                            object_id=entitlement.pk,
                            metadata={
                                "order_reference": order.order_reference,
                                "line_reference": item.line_reference,
                                "resource_id": str(snapshot["resource_id"]),
                                "source_event_id": str(outbox.event_id),
                            },
                            correlation_id=outbox.correlation_id,
                        )
                    entitlement_ids.append(str(entitlement.pk))
                inbox.processing_status = "processed"
                inbox.processed_at = now
                inbox.failure_code = ""
                inbox.save(
                    update_fields=(
                        "processing_status",
                        "processed_at",
                        "failure_code",
                    )
                )
                return {
                    "processing_status": "processed",
                    "entitlement_ids": entitlement_ids,
                }
        except (DomainError, IntegrityError, ValueError, TypeError) as exc:
            code = getattr(exc, "code", "ENTITLEMENT_PROCESSING_FAILED")
            if code in {
                "PAYMENT_EVENT_NOT_VERIFIED",
                "PAYMENT_EVENT_MISMATCH",
                "ENTITLEMENT_ORDER_MISMATCH",
                "SOURCE_EVENT_PAYLOAD_CONFLICT",
            }:
                self._reject_unverified_event(inbox, outbox, code)
                return {
                    "processing_status": "rejected",
                    "failure_code": code,
                    "entitlement_ids": [],
                }
            EntitlementEventInbox.objects.filter(pk=inbox.pk).update(
                processing_status="failed",
                failure_code=code,
                retry_count=F("retry_count") + 1,
            )
            exception_type = code.lower()[:60]
            EntitlementIntegrationException.objects.get_or_create(
                source_module="payments",
                source_event_id=outbox.event_id,
                exception_type=exception_type,
                status="open",
                defaults={
                    "safe_details": {
                        "order_reference": payload.get("order_reference", ""),
                        "event_id": str(outbox.event_id),
                        "retryable": code in {"ENTITLEMENT_ORDER_PENDING"},
                    }
                },
            )
            return {"processing_status": "failed", "failure_code": code, "entitlement_ids": []}

    @staticmethod
    def _reject_unverified_event(inbox, outbox, code):
        state = (
            "integrity_conflict"
            if code == "SOURCE_EVENT_PAYLOAD_CONFLICT"
            else "rejected"
        )
        EntitlementEventInbox.objects.filter(pk=inbox.pk).update(
            processing_status=state, failure_code=code
        )
        EntitlementIntegrationException.objects.get_or_create(
            source_module="payments",
            source_event_id=outbox.event_id,
            exception_type=code.lower()[:60],
            status="open",
            defaults={
                "safe_details": {
                    "event_id": str(outbox.event_id),
                    "order_reference": outbox.payload.get("order_reference", ""),
                    "retryable": False,
                }
            },
        )

    @staticmethod
    def _emit_granted(entitlement, payment_payload, item, access_types):
        event_id = uuid.uuid5(
            uuid.NAMESPACE_URL, f"entitlement-granted:{entitlement.pk}"
        )
        payload = {
            "event_id": str(event_id),
            "event_type": "entitlement.granted",
            "schema_version": 1,
            "entitlement_id": str(entitlement.pk),
            "owner_user_id": str(entitlement.owner_id),
            "resource_id": str(entitlement.resource_id),
            "resource_version_id": str(entitlement.resource_version_id or ""),
            "order_reference": entitlement.source_order_reference,
            "order_item_reference": item.line_reference,
            "payment_attempt_reference": entitlement.source_payment_attempt_reference,
            "access_types": access_types,
            "valid_from": entitlement.valid_from.isoformat(),
            "valid_until": entitlement.valid_until.isoformat()
            if entitlement.valid_until
            else None,
            "correlation_id": payment_payload.get("correlation_id", ""),
        }
        return EntitlementOutboxEvent.objects.get_or_create(
            idempotency_key=f"entitlement-granted:{entitlement.pk}",
            defaults={
                "event_id": event_id,
                "event_type": "entitlement.granted",
                "aggregate_reference": str(entitlement.pk),
                "correlation_id": payment_payload.get("correlation_id", ""),
                "payload": payload,
                "available_at": timezone.now(),
            },
        )[0]

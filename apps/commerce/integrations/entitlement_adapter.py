class EntitlementAdapter:
    """Entitlements handoff seam; Commerce never creates access grants."""

    def publish_order_paid(self, *, order):
        # The Commerce outbox owns durable event capture; a consumer is not installed yet.
        return {"status": "pending_integration", "order_reference": order.order_reference}

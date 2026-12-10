TRUSTED_PAYMENT_EVENTS = {
    "payment.captured": {
        "notification_event_code": "payment.success",
        "recipient_strategy": "payment_order_customer",
        "required_payment_status": "captured",
    },
    "payment.failed": {
        "notification_event_code": "payment.failed",
        "recipient_strategy": "payment_order_customer",
        "required_payment_status": "failed",
    },
    "refund.completed": {
        "notification_event_code": "payment.refund.completed",
        "recipient_strategy": "refund_order_customer",
    },
}

TRUSTED_SOURCE_MODULES = {"payments": TRUSTED_PAYMENT_EVENTS}
SAFE_CONTEXT_KEYS = {"order_reference", "amount_display", "currency"}

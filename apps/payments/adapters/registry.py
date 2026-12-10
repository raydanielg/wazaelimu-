from apps.payments.exceptions import PaymentProviderError


class ProviderAdapterRegistry:
    """An explicit allow-list; database values never become Python import paths."""

    def __init__(self):
        self._adapters = {}

    def register(self, code, adapter):
        normalized = str(code).strip().lower()
        declared = str(getattr(adapter, "adapter_code", "")).strip().lower()
        if not normalized or declared != normalized:
            raise ValueError("Provider adapters require a stable adapter code.")
        self._adapters[normalized] = adapter
        return adapter

    def unregister(self, code):
        self._adapters.pop(str(code).strip().lower(), None)

    def get(self, provider):
        adapter = self._adapters.get(provider.adapter_code.lower())
        if adapter is None:
            raise PaymentProviderError(
                "No approved adapter is registered for this provider.",
                code="PAYMENT_PROVIDER_UNAVAILABLE",
            )
        return adapter

    def registered_codes(self):
        return tuple(sorted(self._adapters))


provider_adapter_registry = ProviderAdapterRegistry()

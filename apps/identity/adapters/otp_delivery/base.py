class OTPDeliveryAdapter:
    def send(self, destination: str, code: str, purpose: str):
        raise NotImplementedError

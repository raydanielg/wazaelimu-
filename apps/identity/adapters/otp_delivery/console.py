import logging

from .base import OTPDeliveryAdapter

logger = logging.getLogger(__name__)


class ConsoleOTPDeliveryAdapter(OTPDeliveryAdapter):
    def send(self, destination: str, code: str, purpose: str):
        logger.info(
            "Development OTP delivery destination=%s purpose=%s code=%s", destination, purpose, code
        )
        return True

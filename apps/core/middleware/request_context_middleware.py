import re
import threading
import uuid

_REQUEST_STATE = threading.local()
_CORRELATION_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.:-]{8,100}$")


def get_correlation_id():
    return getattr(_REQUEST_STATE, "correlation_id", None)


class RequestContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        supplied = request.headers.get("X-Correlation-ID", "")
        if supplied and _CORRELATION_ID_PATTERN.fullmatch(supplied):
            correlation_id = supplied
        else:
            correlation_id = str(uuid.uuid4())

        request.correlation_id = correlation_id
        _REQUEST_STATE.correlation_id = correlation_id
        try:
            response = self.get_response(request)
        finally:
            _REQUEST_STATE.correlation_id = None
        response["X-Correlation-ID"] = correlation_id
        return response

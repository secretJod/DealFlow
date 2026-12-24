"""Request ID + access log middleware (#79)."""
import logging
import re
import time
import uuid

from .logging import request_id_var

logger = logging.getLogger("dealflow.access")
_SAFE_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class RequestIDMiddleware:
    """Use the caller's X-Request-ID if it is safe, otherwise make one. Echo it
    on the response and log one JSON line per request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get("X-Request-ID", "")
        request_id = incoming if _SAFE_ID.match(incoming) else uuid.uuid4().hex
        request.request_id = request_id
        # Downstream code (AI chat proxy) reads META to forward the same id.
        request.META["HTTP_X_REQUEST_ID"] = request_id
        token = request_id_var.set(request_id)
        start = time.monotonic()
        try:
            response = self.get_response(request)
            response["X-Request-ID"] = request_id
            user = getattr(request, "user", None)
            logger.info("%s %s %s", request.method, request.path, response.status_code, extra={
                "method": request.method,
                "path": request.path,
                "status": response.status_code,
                "duration_ms": round((time.monotonic() - start) * 1000, 1),
                "user_id": user.id if user is not None and user.is_authenticated else None,
            })
            return response
        finally:
            request_id_var.reset(token)

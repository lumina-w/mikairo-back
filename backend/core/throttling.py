from typing import Any

from rest_framework.request import Request
from rest_framework.throttling import AnonRateThrottle, ScopedRateThrottle, UserRateThrottle


class AnonThrottle(AnonRateThrottle):
    scope = "anon"


class UserThrottle(UserRateThrottle):
    """General per-user limit; anonymous requests are counted by AnonThrottle."""

    scope = "user"

    def allow_request(self, request: Request, view: Any) -> bool:
        if not (request.user and request.user.is_authenticated):
            return True
        return super().allow_request(request, view)


class ScopedThrottle(ScopedRateThrottle):
    """Endpoint-specific limit (`throttle_scope` on the view), per user or IP."""

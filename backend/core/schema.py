"""drf-spectacular helpers shared by every app."""

from typing import Any

from drf_spectacular import openapi
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from drf_spectacular.utils import OpenApiParameter

IDEMPOTENCY_KEY = OpenApiParameter(
    name="Idempotency-Key",
    location=OpenApiParameter.HEADER,
    required=True,
    type=str,
    description="Client-generated key; same key and body replay the stored response for 24 hours.",
)
IF_UNMODIFIED_SINCE = OpenApiParameter(
    name="If-Unmodified-Since",
    location=OpenApiParameter.HEADER,
    required=False,
    type=str,
    description="HTTP-date; a newer server copy answers 409 stale_update.",
)


class AutoSchema(openapi.AutoSchema):
    """drf-spectacular AutoSchema that documents an explicit DELETE body.

    `DELETE /me` takes a confirmation body (contract); spectacular drops
    bodies on DELETE, so a view opts in with `delete_has_body = True`.
    """

    def _get_request_body(self, direction: str = "request") -> Any:
        if self.method == "DELETE" and getattr(self.view, "delete_has_body", False):
            self.method = "POST"
            try:
                return super()._get_request_body(direction)
            finally:
                self.method = "DELETE"
        return super()._get_request_body(direction)


class SessionAuthenticationScheme(OpenApiAuthenticationExtension):
    target_class = "core.authentication.SessionAuthentication"
    name = "sessionCookie"

    def get_security_definition(self, auto_schema: Any) -> dict[str, str]:
        return {"type": "apiKey", "in": "cookie", "name": "sessionid"}

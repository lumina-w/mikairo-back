"""Optimistic concurrency for PATCH (If-Unmodified-Since or `updated_at`)."""

from datetime import datetime
from typing import Any

from django.utils.http import parse_http_date_safe
from rest_framework.fields import DateTimeField
from rest_framework.request import Request

from core.errors import ApiError, ErrorCode


def ensure_not_stale(request: Request, instance: Any, current: dict[str, Any]) -> None:
    """Raise 409 stale_update when the client's version is older than the server's.

    `current` is the serialized server version, returned in the problem.
    """
    server: datetime = instance.updated_at
    sent = request.data.get("updated_at") if hasattr(request.data, "get") else None
    if sent:
        try:
            client = DateTimeField().to_internal_value(sent)
        except Exception:  # invalid values are reported by the serializer
            return
        if server > client:
            raise ApiError(409, ErrorCode.STALE_UPDATE, extra={"current": current})
        return
    header = request.META.get("HTTP_IF_UNMODIFIED_SINCE")
    if header:
        timestamp = parse_http_date_safe(header)
        if timestamp is not None and int(server.timestamp()) > timestamp:
            raise ApiError(409, ErrorCode.STALE_UPDATE, extra={"current": current})

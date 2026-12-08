"""`Idempotency-Key` handling for operations with a cost (docs/api/README.md)."""

import hashlib
import json
from collections.abc import Callable
from datetime import timedelta
from functools import wraps
from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.utils.encoders import JSONEncoder

from core.errors import ApiError, ErrorCode
from core.models import IdempotencyRecord

HEADER = "HTTP_IDEMPOTENCY_KEY"
MAX_KEY_LENGTH = 64
MIN_KEY_LENGTH = 8


def _request_hash(request: Request) -> str:
    if request.content_type and request.content_type.startswith("multipart/"):
        digest = hashlib.sha256()
        for name in sorted(request.FILES):
            for chunk in request.FILES[name].chunks():
                digest.update(chunk)
            request.FILES[name].seek(0)
        return digest.hexdigest()
    try:
        canonical = json.dumps(request.data, sort_keys=True, default=str)
    except TypeError:
        canonical = request.body.decode("utf-8", "replace")
    return hashlib.sha256(canonical.encode()).hexdigest()


def idempotent(scope: str) -> Callable[[Callable[..., Response]], Callable[..., Response]]:
    """Decorate a view method: require the key, replay stored responses."""

    def decorator(method: Callable[..., Response]) -> Callable[..., Response]:
        @wraps(method)
        def wrapper(view: Any, request: Request, *args: Any, **kwargs: Any) -> Response:
            key = request.META.get(HEADER, "").strip()
            if not key:
                raise ApiError(
                    422, ErrorCode.IDEMPOTENCY_KEY_REQUIRED, _("Send an Idempotency-Key header.")
                )
            if not MIN_KEY_LENGTH <= len(key) <= MAX_KEY_LENGTH:
                raise ApiError(
                    400,
                    ErrorCode.VALIDATION_ERROR,
                    _("One or more fields are invalid."),
                    errors={
                        "Idempotency-Key": [
                            {"code": "invalid", "message": str(_("8 to 64 characters."))}
                        ]
                    },
                )
            user: Any = request.user
            body_hash = _request_hash(request)
            existing = IdempotencyRecord.objects.filter(user=user, scope=scope, key=key).first()
            if existing is not None:
                if existing.request_hash != body_hash:
                    raise ApiError(422, ErrorCode.IDEMPOTENCY_KEY_REUSED)
                return Response(existing.response_body, status=existing.response_status)

            response = method(view, request, *args, **kwargs)
            if response.status_code < 500:
                try:
                    with transaction.atomic():
                        IdempotencyRecord.objects.create(
                            user=user,
                            scope=scope,
                            key=key,
                            request_hash=body_hash,
                            response_status=response.status_code,
                            response_body=json.loads(json.dumps(response.data, cls=JSONEncoder)),
                        )
                except IntegrityError:
                    # A concurrent request with the same key won the race; both
                    # executed the same idempotent service, the first record stays.
                    pass
            return response

        return wrapper

    return decorator


def purge_expired_records() -> int:
    cutoff = timezone.now() - timedelta(hours=settings.IDEMPOTENCY_TTL_HOURS)
    deleted, _rows = IdempotencyRecord.objects.filter(created_at__lt=cutoff).delete()
    return deleted

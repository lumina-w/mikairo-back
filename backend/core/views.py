from django.conf import settings
from django.http import HttpRequest, JsonResponse
from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from . import enums
from .errors import TITLES, ErrorCode
from .exceptions import PROBLEM_BASE_URI, PROBLEM_CONTENT_TYPE
from .serializers import EnumsSerializer, HealthSerializer


class HealthView(APIView):
    """Liveness: no database call, no version or host information."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getHealth", tags=["meta"], auth=[], responses={200: HealthSerializer}
    )
    def get(self, request: Request) -> Response:
        return Response({"status": "ok"})


class EnumsView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getEnums", tags=["meta"], auth=[], responses={200: EnumsSerializer}
    )
    def get(self, request: Request) -> Response:
        data = {
            "units": enums.Unit.values,
            "frequencies": enums.Frequency.values,
            "habit_kinds": enums.HabitKind.values,
            "link_types": enums.LinkType.values,
            "category_colors": enums.CategoryColor.values,
            "milestone_thresholds": list(enums.MILESTONE_THRESHOLDS),
            "locales": [code for code, _name in settings.LANGUAGES],
            "themes": ["light", "dark", "system"],
            "notification_types": enums.NotificationType.values,
            "limits": enums.LIMITS,
            "gamification": {
                "coins_per_minimum": settings.COINS_PER_MINIMUM,
                "coins_per_target": settings.COINS_PER_TARGET,
                "streak_freeze_price": settings.STREAK_FREEZE_PRICE,
                "streak_freeze_window_hours": settings.STREAK_FREEZE_WINDOW_HOURS,
                "streak_freeze_max_available": settings.STREAK_FREEZE_MAX_AVAILABLE,
            },
            "privacy_policy_version": settings.PRIVACY_POLICY_VERSION,
        }
        response = Response(data)
        response["Cache-Control"] = "public, max-age=3600"
        return response


def _problem(request: HttpRequest, status: int, code: str) -> JsonResponse:
    body = {
        "type": PROBLEM_BASE_URI + code,
        "title": str(TITLES[code]),
        "status": status,
        "code": code,
        "instance": request.path,
    }
    return JsonResponse(body, status=status, content_type=PROBLEM_CONTENT_TYPE)


def not_found(request: HttpRequest, exception: Exception | None = None) -> JsonResponse:
    return _problem(request, 404, ErrorCode.NOT_FOUND)


def server_error(request: HttpRequest) -> JsonResponse:
    _("Server error")
    return _problem(request, 500, ErrorCode.SERVER_ERROR)

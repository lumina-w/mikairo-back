from django.conf import settings
from django.http import HttpRequest, JsonResponse
from django.utils.translation import gettext as _
from drf_spectacular.renderers import (
    OpenApiJsonRenderer,
    OpenApiJsonRenderer2,
    OpenApiYamlRenderer,
    OpenApiYamlRenderer2,
)
from drf_spectacular.utils import extend_schema
from drf_spectacular.views import SpectacularRedocView, SpectacularSwaggerSplitView
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core import enums
from core.authentication import SessionAuthentication
from core.errors import TITLES, ErrorCode
from core.exceptions import PROBLEM_BASE_URI, PROBLEM_CONTENT_TYPE
from core.serializers import EnumsSerializer, HealthSerializer
from core.services.api_reference import build_reference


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


# OpenAPI reference for Lúmina W developers: each view pins a staff
# (`is_staff`) Django session, whatever the API default becomes. Anonymous
# answers 401, an authenticated non-staff user 403.


class ApiReferenceSchemaView(APIView):
    """The approved contract as YAML (default) or JSON (`Accept: application/json`)."""

    schema = None
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAdminUser]
    renderer_classes = [
        OpenApiYamlRenderer,
        OpenApiYamlRenderer2,
        OpenApiJsonRenderer,
        OpenApiJsonRenderer2,
    ]

    def get(self, request: Request) -> Response:
        return Response(build_reference(request.build_absolute_uri("/api/v1")))


class ApiReferenceSwaggerView(SpectacularSwaggerSplitView):
    """Swagger UI; the init script is a separate request, so no inline script."""

    url_name = "api-schema"
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAdminUser]


class ApiReferenceRedocView(SpectacularRedocView):
    url_name = "api-schema"
    # drf-spectacular's own template loads Google Fonts; this one loads nothing remote.
    template_name = "core/redoc.html"
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAdminUser]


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

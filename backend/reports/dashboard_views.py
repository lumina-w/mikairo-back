from collections.abc import Callable
from typing import Any

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from reports import dashboard_serializers as ds
from reports.selectors import dashboard

FILTERS = [
    OpenApiParameter(
        "category", OpenApiTypes.STR, description="Category id, or `none` for uncategorized habits."
    ),
    OpenApiParameter("kind", enum=["positive", "negative"]),
]
RANGE = [
    OpenApiParameter("period", enum=ds.PERIODS),
    OpenApiParameter(
        "anchor",
        OpenApiTypes.DATE,
        description=(
            "Any date inside the wanted week, month or quarter. "
            "Default: today (user's timezone)."
        ),
    ),
    *FILTERS,
]


def _view(
    operation_id: str, output: type[serializers.Serializer], build: Callable[[Any], dict]
) -> type[APIView]:
    class DashboardView(APIView):
        @extend_schema(
            operation_id=operation_id, tags=["dashboard"], parameters=RANGE, responses={200: output}
        )
        def get(self, request: Request) -> Response:
            query = ds.DashboardQuerySerializer(data=request.query_params)
            query.is_valid(raise_exception=True)
            scope = dashboard.Scope(request.user, **query.validated_data)
            return Response(output(build(scope)).data)

    DashboardView.__name__ = DashboardView.__qualname__ = f"{operation_id[3:]}View"
    return DashboardView


SummaryView = _view("getDashboardSummary", ds.DashboardSummarySerializer, dashboard.summary)
HabitsView = _view("getDashboardHabits", ds.DashboardHabitsSerializer, dashboard.habits)
CategoriesView = _view(
    "getDashboardCategories", ds.DashboardCategoriesSerializer, dashboard.categories
)
TrendView = _view("getDashboardTrend", ds.DashboardTrendSerializer, dashboard.trend)
PlannedView = _view(
    "getDashboardPlannedVsLogged", ds.DashboardPlannedSerializer, dashboard.planned_vs_logged
)
FocusView = _view("getDashboardFocus", ds.DashboardFocusSerializer, dashboard.focus)


class HeatmapView(APIView):
    @extend_schema(
        operation_id="getDashboardHeatmap",
        tags=["dashboard"],
        parameters=[OpenApiParameter("year", OpenApiTypes.INT, required=True), *FILTERS],
        responses={200: ds.DashboardHeatmapSerializer},
    )
    def get(self, request: Request) -> Response:
        query = ds.HeatmapQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        params = dict(query.validated_data)
        year = params.pop("year")
        scope = dashboard.Scope(request.user, **params)
        return Response(ds.DashboardHeatmapSerializer(dashboard.heatmap(scope, year)).data)

from typing import Any

from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from reports.models import WeeklyReport
from reports.serializers import WeeklyReportListItemSerializer, WeeklyReportSerializer

WEEK_START = OpenApiParameter("week_start", OpenApiTypes.DATE, OpenApiParameter.PATH)


class WeeklyReportListView(generics.ListAPIView):
    serializer_class = WeeklyReportListItemSerializer

    def get_queryset(self):
        user: Any = self.request.user
        return WeeklyReport.objects.filter(user=user).order_by("-week_start")

    @extend_schema(operation_id="listWeeklyReports", tags=["reports"])
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return super().get(request, *args, **kwargs)


def _report(request: Request, week_start: Any) -> WeeklyReport:
    user: Any = request.user
    return get_object_or_404(WeeklyReport, user=user, week_start=week_start)


class WeeklyReportDetailView(APIView):
    @extend_schema(
        operation_id="getWeeklyReport",
        tags=["reports"],
        parameters=[WEEK_START],
        responses={200: WeeklyReportSerializer},
    )
    def get(self, request: Request, week_start: Any) -> Response:
        return Response(WeeklyReportSerializer(_report(request, week_start)).data)


class WeeklyReportReadView(APIView):
    @extend_schema(
        operation_id="readWeeklyReport",
        tags=["reports"],
        parameters=[WEEK_START],
        request=None,
        responses={200: WeeklyReportSerializer},
    )
    def post(self, request: Request, week_start: Any) -> Response:
        report = _report(request, week_start)
        if report.read_at is None:
            report.read_at = timezone.now()
            report.save(update_fields=["read_at", "updated_at"])
        return Response(WeeklyReportSerializer(report).data)

from typing import Any

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics
from rest_framework.request import Request
from rest_framework.response import Response

from core.concurrency import ensure_not_stale
from core.pagination import StandardCursorPagination
from core.schema import IF_UNMODIFIED_SINCE
from tracking.models import HabitLog
from tracking.selectors.logs import logs_for
from tracking.selectors.stats import habit_stats, history_for
from tracking.serializers import (
    DateRangeSerializer,
    HabitLogCreateSerializer,
    HabitLogSerializer,
    HabitLogUpdateSerializer,
    HabitStatsSerializer,
    PeriodResultSerializer,
    StatsQuerySerializer,
)
from tracking.services.logs import create_log, delete_log, habit_of, update_log

FROM = OpenApiParameter("from", OpenApiTypes.DATE, description="Inclusive local date.")
TO = OpenApiParameter("to", OpenApiTypes.DATE, description="Inclusive local date.")


class LogCursorPagination(StandardCursorPagination):
    ordering = ("-local_date", "-created_at")


class LogListView(generics.ListAPIView):
    serializer_class = HabitLogSerializer
    pagination_class = LogCursorPagination

    def get_queryset(self):
        params = DateRangeSerializer(data=self.request.query_params, require=True)
        params.is_valid(raise_exception=True)
        habit = self.request.query_params.get("habit")
        if habit:
            from rest_framework.fields import UUIDField

            habit = UUIDField().run_validation(habit)
        return logs_for(
            self.request.user, params.validated_data["from"], params.validated_data["to"], habit
        )

    @extend_schema(
        operation_id="listLogs",
        tags=["logs"],
        parameters=[FROM, TO, OpenApiParameter("habit", OpenApiTypes.UUID)],
    )
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)

    @extend_schema(
        operation_id="createLog",
        tags=["logs"],
        request=HabitLogCreateSerializer,
        responses={201: HabitLogSerializer, 200: HabitLogSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = HabitLogCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        log, created = create_log(request.user, serializer.validated_data)
        return Response(HabitLogSerializer(log).data, status=201 if created else 200)


class LogDetailView(generics.GenericAPIView):
    serializer_class = HabitLogSerializer
    lookup_field = "id"

    def get_queryset(self):
        user: Any = self.request.user
        return HabitLog.objects.live().filter(user=user, habit__deleted_at__isnull=True)

    @extend_schema(
        operation_id="updateLog",
        tags=["logs"],
        parameters=[IF_UNMODIFIED_SINCE],
        request=HabitLogUpdateSerializer,
        responses={200: HabitLogSerializer},
    )
    def patch(self, request: Request, id: str) -> Response:
        log = self.get_object()
        serializer = HabitLogUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        ensure_not_stale(request, log, HabitLogSerializer(log).data)
        return Response(HabitLogSerializer(update_log(log, serializer.validated_data)).data)

    @extend_schema(operation_id="deleteLog", tags=["logs"], responses={204: None})
    def delete(self, request: Request, id: str) -> Response:
        delete_log(self.get_object())
        return Response(status=204)


class HabitStatsView(generics.GenericAPIView):
    serializer_class = HabitStatsSerializer

    @extend_schema(
        operation_id="getHabitStats",
        tags=["habits"],
        parameters=[
            OpenApiParameter("period", str, enum=["week", "month", "quarter"]),
            OpenApiParameter("anchor", OpenApiTypes.DATE),
        ],
        responses={200: HabitStatsSerializer},
    )
    def get(self, request: Request, id: str) -> Response:
        habit = habit_of(request.user, id)
        query = StatsQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        data = habit_stats(
            habit, query.validated_data["period"], query.validated_data.get("anchor")
        )
        return Response(HabitStatsSerializer(data).data)


class HabitHistoryView(generics.ListAPIView):
    serializer_class = PeriodResultSerializer

    def get_queryset(self):
        habit = habit_of(self.request.user, self.kwargs["id"])
        params = DateRangeSerializer(data=self.request.query_params, max_days=3660)
        params.is_valid(raise_exception=True)
        return history_for(
            habit, params.validated_data.get("from"), params.validated_data.get("to")
        )

    @extend_schema(operation_id="getHabitHistory", tags=["habits"], parameters=[FROM, TO])
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)

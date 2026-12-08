"""Today, Week, Calendar and offline sync endpoints."""

from datetime import timedelta
from typing import Any

from django.utils.translation import gettext_lazy as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.errors import field_error
from core.idempotency import idempotent
from core.periods import week_start
from core.schema import IDEMPOTENCY_KEY
from core.time import local_today
from tracking.selectors.views import day_view, month_view, today_view, week_view
from tracking.services.sync import encode_cursor, pull, push
from tracking.view_serializers import (
    CalendarDaySerializer,
    CalendarMonthSerializer,
    MonthQuerySerializer,
    SyncPullQuerySerializer,
    SyncPullResponseSerializer,
    SyncPushRequestSerializer,
    SyncPushResponseSerializer,
    TodayQuerySerializer,
    TodaySerializer,
    WeekQuerySerializer,
    WeekSerializer,
)


class TodayView(APIView):
    @extend_schema(
        operation_id="getToday",
        tags=["views"],
        parameters=[OpenApiParameter("date", OpenApiTypes.DATE)],
        responses={200: TodaySerializer},
    )
    def get(self, request: Request) -> Response:
        user: Any = request.user
        query = TodayQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        day = query.validated_data.get("date")
        if day is not None and day > local_today(user) + timedelta(days=1):
            raise field_error("date", "out_of_range", _("At most one day ahead."))
        return Response(TodaySerializer(today_view(user, day)).data)


class WeekView(APIView):
    @extend_schema(
        operation_id="getWeek",
        tags=["views"],
        parameters=[OpenApiParameter("start", OpenApiTypes.DATE)],
        responses={200: WeekSerializer},
    )
    def get(self, request: Request) -> Response:
        user: Any = request.user
        query = WeekQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        start = query.validated_data.get("start") or week_start(
            local_today(user), user.week_start_day
        )
        if week_start(start, user.week_start_day) != start:
            raise field_error("start", "not_week_start", _("Must be the first day of a week."))
        return Response(WeekSerializer(week_view(user, start)).data)


class CalendarMonthView(APIView):
    @extend_schema(
        operation_id="getCalendarMonth",
        tags=["views"],
        parameters=[
            OpenApiParameter("year", OpenApiTypes.INT, required=True),
            OpenApiParameter("month", OpenApiTypes.INT, required=True),
        ],
        responses={200: CalendarMonthSerializer},
    )
    def get(self, request: Request) -> Response:
        query = MonthQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        data = month_view(request.user, query.validated_data["year"], query.validated_data["month"])
        return Response(CalendarMonthSerializer(data).data)


class CalendarDayView(APIView):
    @extend_schema(
        operation_id="getCalendarDay",
        tags=["views"],
        parameters=[OpenApiParameter("date", OpenApiTypes.DATE, OpenApiParameter.PATH)],
        responses={200: CalendarDaySerializer},
    )
    def get(self, request: Request, date: Any) -> Response:
        return Response(CalendarDaySerializer(day_view(request.user, date)).data)


class SyncPushView(APIView):
    throttle_scope = "sync"

    @extend_schema(
        operation_id="pushSync",
        tags=["sync"],
        parameters=[IDEMPOTENCY_KEY],
        request=SyncPushRequestSerializer,
        responses={200: SyncPushResponseSerializer},
    )
    @idempotent("pushSync")
    def post(self, request: Request) -> Response:
        from core.models import committed_change_seq

        body = SyncPushRequestSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        results = push(request.user, body.validated_data["operations"])
        return Response(
            SyncPushResponseSerializer(
                {"results": results, "cursor": encode_cursor(committed_change_seq())}
            ).data
        )


class SyncPullView(APIView):
    throttle_scope = "sync"

    @extend_schema(
        operation_id="pullSync",
        tags=["sync"],
        parameters=[
            OpenApiParameter("cursor", OpenApiTypes.STR),
            OpenApiParameter("limit", OpenApiTypes.INT),
        ],
        responses={200: SyncPullResponseSerializer},
    )
    def get(self, request: Request) -> Response:
        query = SyncPullQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        data = pull(request.user, query.validated_data.get("cursor"), query.validated_data["limit"])
        return Response(SyncPullResponseSerializer(data).data)

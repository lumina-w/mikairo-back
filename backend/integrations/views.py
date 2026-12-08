from datetime import timedelta
from typing import Any
from urllib.parse import urlencode

from django.conf import settings
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import generics, serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.errors import ApiError, ErrorCode
from core.time import local_midnight
from integrations.models import CalendarConnection, CalendarSource, CalendarStatus
from integrations.selectors.calendar import instances_between, integration_status, series_for
from integrations.serializers import (
    AuthorizationUrlSerializer,
    CalendarEventInstanceSerializer,
    CalendarIntegrationSerializer,
    CalendarSeriesSerializer,
    CalendarSourceSerializer,
    CalendarSourceUpdateSerializer,
    SyncQueuedSerializer,
)
from integrations.services.links import linked_habit_ids
from integrations.services.oauth import complete_callback, disconnect, start_connect
from integrations.services.sync import set_source_included
from tracking.serializers import DateRangeSerializer


class CalendarIntegrationView(APIView):
    @extend_schema(
        operation_id="getCalendarIntegration",
        tags=["integrations"],
        responses={200: CalendarIntegrationSerializer},
    )
    def get(self, request: Request) -> Response:
        return Response(CalendarIntegrationSerializer(integration_status(request.user)).data)


class GoogleConnectView(APIView):
    throttle_scope = "calendar_connect"

    @extend_schema(
        operation_id="connectGoogleCalendar",
        tags=["integrations"],
        request=None,
        responses={200: AuthorizationUrlSerializer},
    )
    def post(self, request: Request) -> Response:
        return Response({"authorization_url": start_connect(request._request)})


class GoogleCallbackView(APIView):
    throttle_scope = "calendar_connect"

    @extend_schema(
        operation_id="googleCalendarCallback",
        tags=["integrations"],
        parameters=[
            OpenApiParameter("code", str),
            OpenApiParameter("state", str, required=True),
            OpenApiParameter("error", str),
        ],
        responses={302: OpenApiResponse(description="Redirect to the PWA")},
    )
    def get(self, request: Request) -> HttpResponseRedirect:
        result = complete_callback(
            request._request,
            request.query_params.get("code"),
            request.query_params.get("state"),
            request.query_params.get("error"),
        )
        query = (
            {"result": "connected"}
            if result == "connected"
            else {"result": "error", "code": result}
        )
        return HttpResponseRedirect(f"{settings.APP_URL}/settings/calendar?{urlencode(query)}")


class GoogleDisconnectView(APIView):
    @extend_schema(
        operation_id="disconnectGoogleCalendar", tags=["integrations"], responses={204: None}
    )
    def delete(self, request: Request) -> Response:
        if not disconnect(request.user, request._request):
            raise ApiError(404, ErrorCode.NOT_FOUND)
        return Response(status=204)


def _connection(request: Request) -> CalendarConnection:
    user: Any = request.user
    connection = CalendarConnection.objects.filter(user=user).first()
    if connection is None:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    return connection


class CalendarSourceListView(generics.ListAPIView):
    serializer_class = CalendarSourceSerializer

    def get_queryset(self):
        return _connection(self.request).sources.all().order_by("-is_primary", "name", "id")

    @extend_schema(operation_id="listCalendarSources", tags=["integrations"])
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)


class CalendarSourceDetailView(APIView):
    @extend_schema(
        operation_id="updateCalendarSource",
        tags=["integrations"],
        request=CalendarSourceUpdateSerializer,
        responses={200: CalendarSourceSerializer},
    )
    def patch(self, request: Request, id: str) -> Response:
        user: Any = request.user
        source = get_object_or_404(CalendarSource, id=id, user=user)
        data = CalendarSourceUpdateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        return Response(
            CalendarSourceSerializer(
                set_source_included(source, data.validated_data["included"])
            ).data
        )


class CalendarSyncView(APIView):
    throttle_scope = "calendar_sync"

    @extend_schema(
        operation_id="syncCalendarNow",
        tags=["integrations"],
        request=None,
        responses={202: SyncQueuedSerializer},
    )
    def post(self, request: Request) -> Response:
        connection = _connection(request)
        if connection.status != CalendarStatus.ACTIVE:
            raise ApiError(404, ErrorCode.NOT_FOUND)
        from integrations.tasks import sync_calendar_connection

        sync_calendar_connection.delay(str(connection.id))
        return Response({"queued": True}, status=202)


class SeriesQuery(serializers.Serializer):
    search = serializers.CharField(required=False, max_length=60)
    source = serializers.UUIDField(required=False)  # type: ignore[assignment]


class CalendarSeriesListView(generics.ListAPIView):
    serializer_class = CalendarSeriesSerializer

    def get_queryset(self):
        query = SeriesQuery(data=self.request.query_params)
        query.is_valid(raise_exception=True)
        return series_for(
            self.request.user,
            query.validated_data.get("search"),
            query.validated_data.get("source"),
        )

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["links"] = linked_habit_ids(list(self.get_queryset().values_list("id", flat=True)))
        return context

    @extend_schema(
        operation_id="listCalendarSeries",
        tags=["integrations"],
        parameters=[OpenApiParameter("search", str), OpenApiParameter("source", OpenApiTypes.UUID)],
    )
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)


class CalendarEventsView(APIView):
    @extend_schema(
        operation_id="listCalendarEvents",
        tags=["integrations"],
        parameters=[
            OpenApiParameter("from", OpenApiTypes.DATE),
            OpenApiParameter("to", OpenApiTypes.DATE),
            OpenApiParameter("series", OpenApiTypes.UUID),
        ],
        responses={200: CalendarEventInstanceSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        params = DateRangeSerializer(data=request.query_params, require=True, max_days=62)
        params.is_valid(raise_exception=True)
        user: Any = request.user
        start = local_midnight(user, params.validated_data["from"])
        end = local_midnight(user, params.validated_data["to"] + timedelta(days=1))
        series = request.query_params.get("series")
        if series:
            serializers.UUIDField().run_validation(series)
        instances = list(instances_between(user, start, end, series))
        links = linked_habit_ids(list({i.series_id for i in instances}))
        return Response(
            CalendarEventInstanceSerializer(instances, many=True, context={"links": links}).data
        )

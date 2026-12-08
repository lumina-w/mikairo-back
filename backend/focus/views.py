from typing import Any

from django.db.models import F, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.concurrency import ensure_not_stale
from core.pagination import StandardCursorPagination
from core.schema import IF_UNMODIFIED_SINCE
from core.time import local_midnight
from focus.models import FocusPreset, FocusSession, FocusStatus
from focus.serializers import (
    CurrentBlockSerializer,
    FocusPresetInputSerializer,
    FocusPresetSerializer,
    FocusPresetUpdateSerializer,
    FocusSessionCreateSerializer,
    FocusSessionSerializer,
    FocusSessionStartedSerializer,
    FocusSessionUpdateSerializer,
)
from focus.services.presets import create_preset, delete_preset, update_preset
from focus.services.sessions import (
    check_preconditions,
    create_session,
    delete_session,
    update_session,
)
from integrations.selectors.calendar import block_in_progress
from tracking.serializers import DateRangeSerializer
from tracking.services.logs import habit_of


def _presets(user: Any):
    return FocusPreset.objects.filter(Q(user=user) | Q(user__isnull=True)).order_by(
        F("user").asc(nulls_first=True), "name", "id"
    )


class FocusPresetListView(generics.ListAPIView):
    serializer_class = FocusPresetSerializer

    def get_queryset(self):
        return _presets(self.request.user)

    @extend_schema(operation_id="listFocusPresets", tags=["focus"])
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)

    @extend_schema(
        operation_id="createFocusPreset",
        tags=["focus"],
        request=FocusPresetInputSerializer,
        responses={201: FocusPresetSerializer},
    )
    def post(self, request: Request) -> Response:
        data = FocusPresetInputSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        return Response(
            FocusPresetSerializer(create_preset(request.user, data.validated_data)).data, status=201
        )


class FocusPresetDetailView(APIView):
    def _preset(self, request: Request, id: str) -> FocusPreset:
        return get_object_or_404(_presets(request.user), id=id)

    @extend_schema(
        operation_id="updateFocusPreset",
        tags=["focus"],
        parameters=[IF_UNMODIFIED_SINCE],
        request=FocusPresetUpdateSerializer,
        responses={200: FocusPresetSerializer},
    )
    def patch(self, request: Request, id: str) -> Response:
        preset = self._preset(request, id)
        data = FocusPresetUpdateSerializer(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        ensure_not_stale(request, preset, FocusPresetSerializer(preset).data)
        values = {k: v for k, v in data.validated_data.items() if k != "updated_at"}
        return Response(FocusPresetSerializer(update_preset(preset, values)).data)

    @extend_schema(operation_id="deleteFocusPreset", tags=["focus"], responses={204: None})
    def delete(self, request: Request, id: str) -> Response:
        delete_preset(self._preset(request, id))
        return Response(status=204)


class SessionCursorPagination(StandardCursorPagination):
    ordering = ("-started_at", "-id")


class SessionFilter(serializers.Serializer):
    habit = serializers.UUIDField(required=False)
    status = serializers.ChoiceField(choices=FocusStatus.choices, required=False)


class FocusSessionListView(generics.ListAPIView):
    serializer_class = FocusSessionSerializer
    pagination_class = SessionCursorPagination

    def get_queryset(self):
        user: Any = self.request.user
        dates = DateRangeSerializer(data=self.request.query_params)
        dates.is_valid(raise_exception=True)
        filters = SessionFilter(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        qs = FocusSession.objects.live().filter(user=user, habit__deleted_at__isnull=True)
        if dates.validated_data.get("from"):
            qs = qs.filter(started_at__gte=local_midnight(user, dates.validated_data["from"]))
        if dates.validated_data.get("to"):
            from datetime import timedelta

            qs = qs.filter(
                started_at__lt=local_midnight(user, dates.validated_data["to"] + timedelta(days=1))
            )
        if filters.validated_data.get("habit"):
            qs = qs.filter(habit_id=filters.validated_data["habit"])
        if filters.validated_data.get("status"):
            qs = qs.filter(status=filters.validated_data["status"])
        return qs

    @extend_schema(
        operation_id="listFocusSessions",
        tags=["focus"],
        parameters=[
            OpenApiParameter("from", OpenApiTypes.DATE),
            OpenApiParameter("to", OpenApiTypes.DATE),
            OpenApiParameter("habit", OpenApiTypes.UUID),
            OpenApiParameter("status", str, enum=FocusStatus.values),
        ],
    )
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)

    @extend_schema(
        operation_id="createFocusSession",
        tags=["focus"],
        request=FocusSessionCreateSerializer,
        responses={201: FocusSessionStartedSerializer, 200: FocusSessionStartedSerializer},
    )
    def post(self, request: Request) -> Response:
        data = FocusSessionCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        session, created, suggestion = create_session(request.user, data.validated_data)
        body = FocusSessionStartedSerializer(
            {"session": session, "suggested_event_instance": suggestion}
        ).data
        return Response(body, status=201 if created else 200)


class FocusSessionDetailView(APIView):
    def _session(self, request: Request, id: str) -> FocusSession:
        user: Any = request.user
        return get_object_or_404(
            FocusSession.objects.live(), id=id, user=user, habit__deleted_at__isnull=True
        )

    @extend_schema(
        operation_id="updateFocusSession",
        tags=["focus"],
        parameters=[IF_UNMODIFIED_SINCE],
        request=FocusSessionUpdateSerializer,
        responses={200: FocusSessionSerializer},
    )
    def patch(self, request: Request, id: str) -> Response:
        session = self._session(request, id)
        data = FocusSessionUpdateSerializer(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        ensure_not_stale(request, session, FocusSessionSerializer(session).data)
        values = {k: v for k, v in data.validated_data.items() if k != "updated_at"}
        return Response(FocusSessionSerializer(update_session(session, values)).data)

    @extend_schema(operation_id="deleteFocusSession", tags=["focus"], responses={204: None})
    def delete(self, request: Request, id: str) -> Response:
        delete_session(self._session(request, id))
        return Response(status=204)


class CurrentBlockView(APIView):
    @extend_schema(
        operation_id="getCurrentBlock",
        tags=["focus"],
        parameters=[OpenApiParameter("habit", OpenApiTypes.UUID, required=True)],
        responses={200: CurrentBlockSerializer},
    )
    def get(self, request: Request) -> Response:
        habit_id = serializers.UUIDField().run_validation(request.query_params.get("habit"))
        habit = habit_of(request.user, habit_id)
        if habit.link_type != "calendar":
            check_preconditions(request.user, habit)
        instance = block_in_progress(request.user, habit.calendar_series_id, timezone.now())
        return Response(CurrentBlockSerializer({"habit": habit.id, "instance": instance}).data)

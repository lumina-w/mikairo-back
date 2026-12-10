from typing import Any

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, serializers
from rest_framework.request import Request
from rest_framework.response import Response

from core.concurrency import ensure_not_stale
from core.enums import HabitKind, LinkType
from core.schema import IF_UNMODIFIED_SINCE
from core.time import local_today
from habits.models import HabitStatus, Reminder
from habits.selectors.habits import filter_habits, habits_for
from habits.serializers import (
    HabitCreateSerializer,
    HabitSerializer,
    HabitUpdateSerializer,
    ReminderInputSerializer,
    ReminderSerializer,
    ReminderUpdateSerializer,
)
from habits.services.habits import (
    apply_due_configs,
    archive_habit,
    create_habit,
    create_reminder,
    delete_habit,
    unarchive_habit,
    update_habit,
    update_reminder,
)


class HabitFilterSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=HabitStatus.choices, required=False)
    kind = serializers.ChoiceField(choices=HabitKind.choices, required=False)
    link_type = serializers.ChoiceField(choices=LinkType.choices, required=False)
    category = serializers.CharField(required=False)
    search = serializers.CharField(required=False, max_length=60)

    def validate_category(self, value: str) -> str:
        if value != "none":
            serializers.UUIDField().to_internal_value(value)
        return value


HABIT_FILTERS = [
    OpenApiParameter("status", str, enum=HabitStatus.values),
    OpenApiParameter("kind", str, enum=HabitKind.values),
    OpenApiParameter(
        "category", str, description="Category id, or `none` for uncategorized habits."
    ),
    OpenApiParameter("link_type", str, enum=LinkType.values),
    OpenApiParameter("search", str),
]


class HabitMixin:
    def get_queryset(self):
        user: Any = self.request.user  # type: ignore[attr-defined]
        apply_due_configs(user)
        return habits_for(user)

    def get_serializer_context(self):
        return {"request": self.request, "today": local_today(self.request.user)}  # type: ignore[attr-defined]

    def _out(self, habit):
        user: Any = self.request.user  # type: ignore[attr-defined]
        fresh = habits_for(user).get(id=habit.id)
        return HabitSerializer(fresh, context=self.get_serializer_context()).data


class HabitListView(HabitMixin, generics.ListAPIView):
    serializer_class = HabitSerializer

    def get_queryset(self):
        params = HabitFilterSerializer(data=self.request.query_params)
        params.is_valid(raise_exception=True)
        return filter_habits(super().get_queryset(), params.validated_data)

    @extend_schema(operation_id="listHabits", tags=["habits"], parameters=HABIT_FILTERS)
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)

    @extend_schema(
        operation_id="createHabit",
        tags=["habits"],
        request=HabitCreateSerializer,
        responses={201: HabitSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = HabitCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        habit = create_habit(request.user, serializer.validated_data)
        return Response(self._out(habit), status=201)


class HabitDetailView(HabitMixin, generics.GenericAPIView):
    serializer_class = HabitSerializer
    lookup_field = "id"

    @extend_schema(operation_id="getHabit", tags=["habits"], responses={200: HabitSerializer})
    def get(self, request: Request, id: str) -> Response:
        return Response(
            HabitSerializer(self.get_object(), context=self.get_serializer_context()).data
        )

    @extend_schema(
        operation_id="updateHabit",
        tags=["habits"],
        parameters=[IF_UNMODIFIED_SINCE],
        request=HabitUpdateSerializer,
        responses={200: HabitSerializer},
    )
    def patch(self, request: Request, id: str) -> Response:
        habit = self.get_object()
        serializer = HabitUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        ensure_not_stale(
            request, habit, HabitSerializer(habit, context=self.get_serializer_context()).data
        )
        update_habit(habit, serializer.validated_data)
        return Response(self._out(habit))

    @extend_schema(operation_id="deleteHabit", tags=["habits"], responses={204: None})
    def delete(self, request: Request, id: str) -> Response:
        delete_habit(self.get_object())
        return Response(status=204)


class HabitArchiveView(HabitMixin, generics.GenericAPIView):
    serializer_class = HabitSerializer
    lookup_field = "id"

    @extend_schema(
        operation_id="archiveHabit", tags=["habits"], request=None, responses={200: HabitSerializer}
    )
    def post(self, request: Request, id: str) -> Response:
        return Response(self._out(archive_habit(self.get_object())))


class HabitUnarchiveView(HabitMixin, generics.GenericAPIView):
    serializer_class = HabitSerializer
    lookup_field = "id"

    @extend_schema(
        operation_id="unarchiveHabit",
        tags=["habits"],
        request=None,
        responses={200: HabitSerializer},
    )
    def post(self, request: Request, id: str) -> Response:
        return Response(self._out(unarchive_habit(self.get_object())))


class HabitReminderListView(HabitMixin, generics.ListAPIView):
    serializer_class = ReminderSerializer

    def _habit(self):
        user: Any = self.request.user
        return get_object_or_404(habits_for(user), id=self.kwargs["id"])

    def get_queryset(self):
        user: Any = self.request.user
        return Reminder.objects.filter(user=user, habit=self._habit()).order_by("local_time", "id")

    @extend_schema(operation_id="listReminders", tags=["habits"])
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)

    @extend_schema(
        operation_id="createReminder",
        tags=["habits"],
        request=ReminderInputSerializer,
        responses={201: ReminderSerializer},
    )
    def post(self, request: Request, id: str) -> Response:
        habit = self._habit()
        serializer = ReminderInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(
            ReminderSerializer(create_reminder(habit, serializer.validated_data)).data, status=201
        )


class ReminderDetailView(generics.GenericAPIView):
    serializer_class = ReminderSerializer
    lookup_field = "id"

    def get_queryset(self):
        user: Any = self.request.user
        return Reminder.objects.filter(user=user, habit__deleted_at__isnull=True)

    @extend_schema(
        operation_id="updateReminder",
        tags=["habits"],
        parameters=[IF_UNMODIFIED_SINCE],
        request=ReminderUpdateSerializer,
        responses={200: ReminderSerializer},
    )
    def patch(self, request: Request, id: str) -> Response:
        reminder = self.get_object()
        serializer = ReminderUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        ensure_not_stale(request, reminder, ReminderSerializer(reminder).data)
        return Response(
            ReminderSerializer(update_reminder(reminder, serializer.validated_data)).data
        )

    @extend_schema(operation_id="deleteReminder", tags=["habits"], responses={204: None})
    def delete(self, request: Request, id: str) -> Response:
        self.get_object().delete()
        return Response(status=204)

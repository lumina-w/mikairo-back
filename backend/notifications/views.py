from typing import Any

from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.pagination import StandardCursorPagination
from notifications.models import Notification
from notifications.serializers import MilestoneSerializer, NotificationSerializer, ReadAllSerializer
from tracking.models import Milestone


class Flags(serializers.Serializer):
    unread = serializers.BooleanField(required=False, allow_null=True, default=None)
    unseen = serializers.BooleanField(required=False, allow_null=True, default=None)
    habit = serializers.UUIDField(required=False)


class NotificationPagination(StandardCursorPagination):
    ordering = ("-created_at", "-id")


class NotificationListView(generics.ListAPIView):
    serializer_class = NotificationSerializer
    pagination_class = NotificationPagination

    def get_queryset(self):
        user: Any = self.request.user
        flags = Flags(data=self.request.query_params)
        flags.is_valid(raise_exception=True)
        qs = Notification.objects.filter(user=user)
        if flags.validated_data.get("unread") is True:
            qs = qs.filter(read_at__isnull=True)
        elif flags.validated_data.get("unread") is False:
            qs = qs.filter(read_at__isnull=False)
        return qs

    @extend_schema(
        operation_id="listNotifications",
        tags=["notifications"],
        parameters=[OpenApiParameter("unread", bool)],
    )
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)


class NotificationReadView(APIView):
    @extend_schema(
        operation_id="readNotification",
        tags=["notifications"],
        request=None,
        responses={200: NotificationSerializer},
    )
    def post(self, request: Request, id: str) -> Response:
        user: Any = request.user
        notification = get_object_or_404(Notification, id=id, user=user)
        if notification.read_at is None:
            notification.read_at = timezone.now()
            notification.save(update_fields=["read_at", "updated_at"])
        return Response(NotificationSerializer(notification).data)


class NotificationReadAllView(APIView):
    @extend_schema(
        operation_id="readAllNotifications",
        tags=["notifications"],
        request=None,
        responses={200: ReadAllSerializer},
    )
    def post(self, request: Request) -> Response:
        user: Any = request.user
        updated = 0
        for notification in Notification.objects.filter(user=user, read_at__isnull=True):
            notification.read_at = timezone.now()
            notification.save(update_fields=["read_at", "updated_at"])
            updated += 1
        return Response({"updated": updated})


class MilestoneListView(generics.ListAPIView):
    serializer_class = MilestoneSerializer

    def get_queryset(self):
        user: Any = self.request.user
        flags = Flags(data=self.request.query_params)
        flags.is_valid(raise_exception=True)
        qs = Milestone.objects.filter(
            user=user, revoked_at__isnull=True, habit__deleted_at__isnull=True
        ).select_related("habit")
        if flags.validated_data.get("unseen") is True:
            qs = qs.filter(seen_at__isnull=True)
        if flags.validated_data.get("habit"):
            qs = qs.filter(habit_id=flags.validated_data["habit"])
        return qs.order_by("-achieved_at", "id")

    @extend_schema(
        operation_id="listMilestones",
        tags=["notifications"],
        parameters=[OpenApiParameter("unseen", bool), OpenApiParameter("habit", OpenApiTypes.UUID)],
    )
    def get(self, request: Request, *args, **kwargs) -> Response:
        return super().get(request, *args, **kwargs)


class MilestoneSeenView(APIView):
    @extend_schema(
        operation_id="seeMilestone",
        tags=["notifications"],
        request=None,
        responses={200: MilestoneSerializer},
    )
    def post(self, request: Request, id: str) -> Response:
        user: Any = request.user
        milestone = get_object_or_404(Milestone, id=id, user=user, revoked_at__isnull=True)
        if milestone.seen_at is None:
            milestone.seen_at = timezone.now()
            milestone.save(update_fields=["seen_at", "updated_at"])
        return Response(MilestoneSerializer(milestone).data)

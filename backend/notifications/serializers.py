from django.utils.translation import gettext as _
from rest_framework import serializers

from core.enums import NotificationType
from notifications.models import Notification
from tracking.models import Milestone


class NotificationSerializer(serializers.ModelSerializer):
    type = serializers.ChoiceField(choices=NotificationType.choices)
    payload = serializers.DictField()
    read_at = serializers.DateTimeField(allow_null=True)

    class Meta:
        model = Notification
        fields = ["id", "type", "payload", "read_at", "created_at"]
        read_only_fields = fields


class ReadAllSerializer(serializers.Serializer):
    updated = serializers.IntegerField(min_value=0)


class MilestoneSerializer(serializers.ModelSerializer):
    habit = serializers.UUIDField(source="habit_id")
    habit_title = serializers.CharField(source="habit.title")
    threshold_days = serializers.ChoiceField(
        choices=[(t, str(t)) for t in (7, 14, 30, 90, 180, 365)]
    )
    seen_at = serializers.DateTimeField(allow_null=True)
    message = serializers.SerializerMethodField()

    class Meta:
        model = Milestone
        fields = [
            "id",
            "habit",
            "habit_title",
            "threshold_days",
            "streak_started_on",
            "achieved_at",
            "seen_at",
            "message",
        ]
        read_only_fields = fields

    def get_message(self, obj: Milestone) -> str:
        return _("%(days)s days in a row. Keep going!") % {"days": obj.threshold_days}

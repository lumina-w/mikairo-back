from rest_framework import serializers

from focus.models import FocusPreset, FocusSession, FocusSource, FocusStatus
from integrations.serializers import CalendarEventInstanceSerializer


class FocusConfigSerializer(serializers.Serializer):
    work_minutes = serializers.IntegerField(min_value=1, max_value=180)
    break_minutes = serializers.IntegerField(min_value=0, max_value=60)
    long_break_minutes = serializers.IntegerField(min_value=1, max_value=60, allow_null=True)
    cycles = serializers.IntegerField(min_value=1, max_value=12)


class FocusPresetSerializer(serializers.ModelSerializer):
    long_break_minutes = serializers.IntegerField(allow_null=True)
    is_default = serializers.BooleanField()

    class Meta:
        model = FocusPreset
        fields = [
            "id",
            "name",
            "work_minutes",
            "break_minutes",
            "long_break_minutes",
            "cycles",
            "is_default",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class FocusPresetInputSerializer(serializers.Serializer):
    name = serializers.CharField(min_length=1, max_length=40)
    work_minutes = serializers.IntegerField(min_value=1, max_value=180)
    break_minutes = serializers.IntegerField(min_value=0, max_value=60)
    long_break_minutes = serializers.IntegerField(
        min_value=1, max_value=60, allow_null=True, required=False
    )
    cycles = serializers.IntegerField(min_value=1, max_value=12)


class FocusPresetUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(min_length=1, max_length=40, required=False)
    work_minutes = serializers.IntegerField(min_value=1, max_value=180, required=False)
    break_minutes = serializers.IntegerField(min_value=0, max_value=60, required=False)
    long_break_minutes = serializers.IntegerField(
        min_value=1, max_value=60, allow_null=True, required=False
    )
    cycles = serializers.IntegerField(min_value=1, max_value=12, required=False)
    updated_at = serializers.DateTimeField(required=False, write_only=True)


class FocusSessionSerializer(serializers.ModelSerializer):
    habit = serializers.UUIDField(source="habit_id")
    event_instance = serializers.UUIDField(source="event_instance_id", allow_null=True)
    preset = serializers.UUIDField(source="preset_id", allow_null=True)
    config = FocusConfigSerializer()
    ended_at = serializers.DateTimeField(allow_null=True)
    focused_seconds = serializers.IntegerField(min_value=0)
    cycles_completed = serializers.IntegerField(min_value=0)
    note = serializers.CharField(allow_null=True)

    class Meta:
        model = FocusSession
        fields = [
            "id",
            "habit",
            "event_instance",
            "preset",
            "config",
            "started_at",
            "ended_at",
            "focused_seconds",
            "cycles_completed",
            "status",
            "source",
            "note",
            "is_deleted",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class FocusSessionCreateSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    habit = serializers.UUIDField()
    event_instance = serializers.UUIDField(allow_null=True, required=False)
    preset = serializers.UUIDField(allow_null=True, required=False)
    config = FocusConfigSerializer(required=False)
    source = serializers.ChoiceField(choices=FocusSource.choices)  # type: ignore[assignment]
    started_at = serializers.DateTimeField()
    ended_at = serializers.DateTimeField(allow_null=True, required=False)
    focused_seconds = serializers.IntegerField(min_value=0, required=False)
    cycles_completed = serializers.IntegerField(min_value=0, required=False)
    note = serializers.CharField(allow_null=True, required=False, max_length=280, allow_blank=True)
    updated_at = serializers.DateTimeField()


class FocusSessionUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=[(FocusStatus.COMPLETED, "completed"), (FocusStatus.INTERRUPTED, "interrupted")],
        required=False,
    )
    ended_at = serializers.DateTimeField(required=False)
    focused_seconds = serializers.IntegerField(min_value=0, required=False)
    cycles_completed = serializers.IntegerField(min_value=0, required=False)
    event_instance = serializers.UUIDField(allow_null=True, required=False)
    note = serializers.CharField(allow_null=True, required=False, max_length=280, allow_blank=True)
    updated_at = serializers.DateTimeField(required=False, write_only=True)


class FocusSessionStartedSerializer(serializers.Serializer):
    session = FocusSessionSerializer()
    suggested_event_instance = CalendarEventInstanceSerializer(allow_null=True)


class CurrentBlockSerializer(serializers.Serializer):
    habit = serializers.UUIDField()
    instance = CalendarEventInstanceSerializer(allow_null=True)


class FocusSessionSyncSerializer(serializers.Serializer):
    """Full session state pushed through `/sync/push`."""

    id = serializers.UUIDField()
    habit = serializers.UUIDField()
    event_instance = serializers.UUIDField(allow_null=True, required=False)
    preset = serializers.UUIDField(allow_null=True, required=False)
    config = FocusConfigSerializer()
    started_at = serializers.DateTimeField()
    ended_at = serializers.DateTimeField(allow_null=True, required=False)
    focused_seconds = serializers.IntegerField(min_value=0)
    cycles_completed = serializers.IntegerField(min_value=0)
    status = serializers.ChoiceField(choices=FocusStatus.choices)
    source = serializers.ChoiceField(choices=FocusSource.choices)  # type: ignore[assignment]
    note = serializers.CharField(allow_null=True, required=False, max_length=280, allow_blank=True)
    updated_at = serializers.DateTimeField()

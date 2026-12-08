from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from core.enums import Frequency, HabitKind, LinkType, Unit
from habits.models import Habit, HabitConfigVersion, Reminder


def decimal_field(**kwargs: Any) -> serializers.DecimalField:
    """Quantities: Decimal with two places, never negative, JSON numbers."""
    return serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0"), coerce_to_string=False, **kwargs
    )


TIME_PATTERN = r"^([01][0-9]|2[0-3]):[0-5][0-9]$"


class CheckinLabelsField(serializers.ListField):
    """Names of the check-in slots: label `i` names `checkin_index = i + 1`."""

    child = serializers.CharField(min_length=1, max_length=24)

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("max_length", 10)
        kwargs.setdefault("allow_null", True)
        super().__init__(**kwargs)


class QuickAddsField(serializers.ListField):
    """One-tap values of Today, in the habit unit: 1 to 4 unique values > 0."""

    child = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.01"), coerce_to_string=False
    )

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("min_length", 1)
        kwargs.setdefault("max_length", 4)
        kwargs.setdefault("allow_null", True)
        super().__init__(**kwargs)

    def to_internal_value(self, data: Any) -> Any:
        values = super().to_internal_value(data)
        if len(set(values)) != len(values):
            raise serializers.ValidationError(_("Each value appears once."), code="not_unique")
        return values


class IsoWeekdaysField(serializers.ListField):
    child = serializers.IntegerField(min_value=1, max_value=7)

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("min_length", 1)
        kwargs.setdefault("max_length", 7)
        super().__init__(**kwargs)


class HabitConfigSerializer(serializers.ModelSerializer):
    minimum = decimal_field(allow_null=True)
    target = decimal_field(allow_null=True)
    schedule_days = IsoWeekdaysField(allow_null=True)

    class Meta:
        model = HabitConfigVersion
        fields = [
            "unit",
            "minimum",
            "target",
            "frequency",
            "schedule_days",
            "times_per_period",
            "checkins_per_day",
            "effective_from",
        ]
        read_only_fields = fields


class CalendarSeriesRefSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    title = serializers.CharField()
    source_name = serializers.CharField()
    is_active = serializers.BooleanField()


class HabitSerializer(serializers.ModelSerializer):
    category = serializers.UUIDField(source="category_id", allow_null=True)
    calendar_series = serializers.UUIDField(source="calendar_series_id", allow_null=True)
    calendar_series_detail = serializers.SerializerMethodField()
    minimum = decimal_field(allow_null=True)
    target = decimal_field(allow_null=True)
    schedule_days = IsoWeekdaysField(allow_null=True)
    times_per_period = serializers.IntegerField(allow_null=True, min_value=1, max_value=31)
    checkins_per_day = serializers.IntegerField(min_value=1, max_value=10)
    scheduled_config = serializers.SerializerMethodField()
    reminders_count = serializers.SerializerMethodField()
    checkin_labels = CheckinLabelsField()
    quick_adds = QuickAddsField()

    class Meta:
        model = Habit
        fields = [
            "id",
            "category",
            "kind",
            "title",
            "description",
            "link_type",
            "calendar_series",
            "calendar_series_detail",
            "calendar_link_broken",
            "unit",
            "minimum",
            "target",
            "frequency",
            "schedule_days",
            "times_per_period",
            "checkins_per_day",
            "checkin_labels",
            "quick_adds",
            "scheduled_config",
            "status",
            "archived_at",
            "archived_reason",
            "keep_logging",
            "current_streak",
            "best_streak",
            "sort_order",
            "reminders_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    @extend_schema_field(CalendarSeriesRefSerializer(allow_null=True))
    def get_calendar_series_detail(self, obj: Habit) -> dict | None:
        if obj.calendar_series_id is None:
            return None
        from integrations.models import CalendarEventSeries

        series = (
            CalendarEventSeries.objects.filter(id=obj.calendar_series_id, user_id=obj.user_id)
            .select_related("source")
            .first()
        )
        if series is None:
            return None
        return {
            "id": series.id,
            "title": series.title,
            "source_name": series.source.name,
            "is_active": series.is_active,
        }

    @extend_schema_field(HabitConfigSerializer(allow_null=True))
    def get_scheduled_config(self, obj: Habit) -> dict | None:
        today: date | None = self.context.get("today")
        versions = getattr(obj, "future_versions", None)
        if versions is None:
            qs = obj.config_versions.all()
            versions = [v for v in qs if today is None or v.effective_from > today]
        pending = [v for v in versions if v.effective_from > obj.config_effective_from]
        return HabitConfigSerializer(pending[0]).data if pending else None

    def get_reminders_count(self, obj: Habit) -> int:
        count = getattr(obj, "reminders_total", None)
        return int(count) if count is not None else obj.reminders.count()


def _as_time(value: str) -> time:
    return datetime.strptime(value, "%H:%M").time()


class ReminderInputSerializer(serializers.Serializer):
    local_time = serializers.RegexField(TIME_PATTERN)
    days = IsoWeekdaysField(allow_null=True, required=False)
    enabled = serializers.BooleanField(default=True)

    def validate_local_time(self, value: str) -> time:
        return _as_time(value)

    def validate_days(self, value: list[int] | None) -> list[int] | None:
        return sorted(set(value)) if value else value


class _RuleFields(serializers.Serializer):
    unit = serializers.ChoiceField(choices=Unit.choices, required=False)
    minimum = decimal_field(allow_null=True, required=False)
    target = decimal_field(allow_null=True, required=False)
    frequency = serializers.ChoiceField(choices=Frequency.choices)
    schedule_days = IsoWeekdaysField(allow_null=True, required=False)
    times_per_period = serializers.IntegerField(
        allow_null=True, required=False, min_value=1, max_value=31
    )
    checkins_per_day = serializers.IntegerField(required=False, min_value=1, max_value=10)


class HabitCreateSerializer(_RuleFields):
    category = serializers.UUIDField(allow_null=True, required=False)
    kind = serializers.ChoiceField(choices=HabitKind.choices)
    title = serializers.CharField(min_length=1, max_length=60)
    description = serializers.CharField(
        max_length=500, allow_null=True, required=False, allow_blank=True
    )
    link_type = serializers.ChoiceField(choices=LinkType.choices)
    calendar_series = serializers.UUIDField(allow_null=True, required=False)
    sort_order = serializers.IntegerField(required=False)
    checkin_labels = CheckinLabelsField(required=False)
    quick_adds = QuickAddsField(required=False)
    keep_logging = serializers.BooleanField(required=False, default=True)
    reminders = ReminderInputSerializer(many=True, required=False, max_length=10)  # type: ignore[call-arg]


class HabitUpdateSerializer(_RuleFields):
    category = serializers.UUIDField(allow_null=True, required=False)
    title = serializers.CharField(min_length=1, max_length=60, required=False)
    description = serializers.CharField(
        max_length=500, allow_null=True, required=False, allow_blank=True
    )
    link_type = serializers.ChoiceField(choices=LinkType.choices, required=False)
    calendar_series = serializers.UUIDField(allow_null=True, required=False)
    sort_order = serializers.IntegerField(required=False)
    checkin_labels = CheckinLabelsField(required=False)
    quick_adds = QuickAddsField(required=False)
    keep_logging = serializers.BooleanField(required=False)
    updated_at = serializers.DateTimeField(required=False, write_only=True)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["frequency"].required = False


class ReminderSerializer(serializers.ModelSerializer):
    habit = serializers.UUIDField(source="habit_id", read_only=True)
    local_time = serializers.SerializerMethodField()
    days = IsoWeekdaysField(allow_null=True, read_only=True)

    class Meta:
        model = Reminder
        fields = ["id", "habit", "local_time", "days", "enabled", "created_at", "updated_at"]
        read_only_fields = fields

    def get_local_time(self, obj: Reminder) -> str:
        return obj.local_time.strftime("%H:%M")


class ReminderUpdateSerializer(serializers.Serializer):
    local_time = serializers.RegexField(TIME_PATTERN, required=False)
    days = IsoWeekdaysField(allow_null=True, required=False)
    enabled = serializers.BooleanField(required=False)
    updated_at = serializers.DateTimeField(required=False, write_only=True)

    def validate_local_time(self, value: str) -> time:
        return _as_time(value)

    def validate_days(self, value: list[int] | None) -> list[int] | None:
        return sorted(set(value)) if value else value

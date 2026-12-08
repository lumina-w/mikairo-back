"""Shapes of the aggregated views and of offline sync (contract: Today, Week, ...)."""

from typing import Any

from drf_spectacular.utils import PolymorphicProxySerializer, extend_schema_field
from rest_framework import serializers

from core.enums import CategoryColor, HabitKind, LinkType, Unit
from core.errors import ERROR_CODES
from focus.serializers import FocusSessionSerializer, FocusSessionSyncSerializer
from habits.models import HabitStatus
from habits.serializers import decimal_field
from integrations.serializers import CalendarEventInstanceSerializer
from tracking.models import NegativeStatus
from tracking.serializers import HabitLogCreateSerializer, HabitLogSerializer

DAY_STATUSES = [
    "met",
    "partial",
    "missed",
    "clean",
    "relapse",
    "protected",
    "not_due",
    "pending",
    "logged",
    "empty",
]
PULL_ENTITIES = [
    "category",
    "habit",
    "reminder",
    "habit_log",
    "focus_session",
    "focus_preset",
    "period_result",
    "milestone",
    "notification",
]
SYNC_ENTITIES = ["habit_log", "focus_session"]


def amount(**kwargs: Any) -> serializers.DecimalField:
    return decimal_field(**kwargs)


class WeekInfoSerializer(serializers.Serializer):
    number = serializers.IntegerField(min_value=1, max_value=53)
    start = serializers.DateField()
    end = serializers.DateField()


class HabitSummarySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    title = serializers.CharField()
    kind = serializers.ChoiceField(choices=HabitKind.choices)
    category = serializers.UUIDField(allow_null=True)
    category_color = serializers.ChoiceField(choices=CategoryColor.choices, allow_null=True)
    unit = serializers.ChoiceField(choices=Unit.choices)
    link_type = serializers.ChoiceField(choices=LinkType.choices)
    status = serializers.ChoiceField(choices=HabitStatus.choices)
    calendar_link_broken = serializers.BooleanField()


class PeriodProgressSerializer(serializers.Serializer):
    period_start = serializers.DateField()
    period_end = serializers.DateField()
    total_value = amount()
    minimum = amount(allow_null=True)
    target = amount(allow_null=True)
    qualifying_days = serializers.IntegerField(allow_null=True, min_value=0)
    required_days = serializers.IntegerField(allow_null=True, min_value=0)
    met_minimum = serializers.BooleanField()
    met_target = serializers.BooleanField()
    at_risk = serializers.BooleanField()


class CalendarBlockSerializer(serializers.Serializer):
    instance = serializers.UUIDField()
    series = serializers.UUIDField()
    title = serializers.CharField()
    start_at = serializers.DateTimeField()
    end_at = serializers.DateTimeField()
    in_progress = serializers.BooleanField()
    habits = serializers.ListField(child=serializers.UUIDField())


class TodayProgressSerializer(serializers.Serializer):
    total_value = amount()
    logs_count = serializers.IntegerField(min_value=0)
    checkins_done = serializers.ListField(child=serializers.IntegerField())
    checkins_per_day = serializers.IntegerField()
    negative_status = serializers.ChoiceField(choices=NegativeStatus.choices, allow_null=True)
    focused_minutes = serializers.IntegerField(allow_null=True, min_value=0)


class StreakSerializer(serializers.Serializer):
    current = serializers.IntegerField(min_value=0)
    best = serializers.IntegerField(min_value=0)


class TodayHabitSerializer(serializers.Serializer):
    habit = HabitSummarySerializer()
    is_due_today = serializers.BooleanField()
    priority = serializers.IntegerField(
        help_text=(
            "Ascending sort key: linked block in progress first, then the other habits. "
            "Archived habits never appear in Today (R8)."
        )
    )
    period = PeriodProgressSerializer()
    today = TodayProgressSerializer()
    streak = StreakSerializer()
    calendar_block = CalendarBlockSerializer(allow_null=True)


class TodaySummarySerializer(serializers.Serializer):
    due = serializers.IntegerField(min_value=0)
    met = serializers.IntegerField(min_value=0)
    pending = serializers.IntegerField(min_value=0)
    at_risk = serializers.IntegerField(min_value=0)


class TodayWalletSerializer(serializers.Serializer):
    balance = serializers.IntegerField(min_value=0)
    available_freezes = serializers.IntegerField(min_value=0)


class WeekDaySerializer(serializers.Serializer):
    """One day of `Today.week_days`: the counts of the `GET /calendar/month` day."""

    date = serializers.DateField()
    due = serializers.IntegerField(min_value=0)
    met = serializers.IntegerField(min_value=0)
    completion_rate = serializers.FloatField(allow_null=True, min_value=0, max_value=1)


class TodaySerializer(serializers.Serializer):
    date = serializers.DateField()
    week = WeekInfoSerializer()
    week_days = WeekDaySerializer(many=True)
    summary = TodaySummarySerializer()
    wallet = TodayWalletSerializer()
    habits = TodayHabitSerializer(many=True)
    calendar_blocks = CalendarBlockSerializer(many=True)
    unread_notifications = serializers.IntegerField(min_value=0)
    unseen_milestones = serializers.IntegerField(min_value=0)


class DayCellSerializer(serializers.Serializer):
    date = serializers.DateField()
    status = serializers.ChoiceField(choices=DAY_STATUSES)
    total_value = amount()
    logs_count = serializers.IntegerField(min_value=0)


class WeekCountersSerializer(serializers.Serializer):
    due_days = serializers.IntegerField(min_value=0)
    met_days = serializers.IntegerField(min_value=0)
    total_value = amount()
    met_minimum = serializers.BooleanField()
    met_target = serializers.BooleanField()


class WeekHabitSerializer(serializers.Serializer):
    habit = HabitSummarySerializer()
    cells = DayCellSerializer(many=True, min_length=7, max_length=7)  # type: ignore[call-arg]
    counters = WeekCountersSerializer()


class WeekSerializer(serializers.Serializer):
    week = WeekInfoSerializer()
    days = serializers.ListField(child=serializers.DateField(), min_length=7, max_length=7)
    habits = WeekHabitSerializer(many=True)
    report_available = serializers.BooleanField()


class MonthDaySerializer(serializers.Serializer):
    date = serializers.DateField()
    due = serializers.IntegerField(min_value=0)
    met = serializers.IntegerField(min_value=0)
    partial = serializers.IntegerField(min_value=0)  # type: ignore[assignment]
    missed = serializers.IntegerField(min_value=0)
    relapse = serializers.IntegerField(min_value=0)
    protected = serializers.IntegerField(min_value=0)
    completion_rate = serializers.FloatField(allow_null=True, min_value=0, max_value=1)


class CalendarMonthSerializer(serializers.Serializer):
    year = serializers.IntegerField()
    month = serializers.IntegerField(min_value=1, max_value=12)
    days = MonthDaySerializer(many=True)


class CalendarDayHabitSerializer(serializers.Serializer):
    habit = HabitSummarySerializer()
    status = serializers.ChoiceField(choices=DAY_STATUSES)
    total_value = amount()
    logs = HabitLogSerializer(many=True)
    sessions = FocusSessionSerializer(many=True)


class CalendarDaySerializer(serializers.Serializer):
    date = serializers.DateField()
    habits = CalendarDayHabitSerializer(many=True)
    events = CalendarEventInstanceSerializer(many=True)


class TodayQuerySerializer(serializers.Serializer):
    date = serializers.DateField(required=False)


class WeekQuerySerializer(serializers.Serializer):
    start = serializers.DateField(required=False)


class MonthQuerySerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=2020, max_value=2100)
    month = serializers.IntegerField(min_value=1, max_value=12)


# ------------------------------------------------------------------------ sync


class SyncDeleteSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    updated_at = serializers.DateTimeField()


SYNC_DATA = PolymorphicProxySerializer(
    component_name="SyncOperationData",
    serializers=[HabitLogCreateSerializer, FocusSessionSyncSerializer, SyncDeleteSerializer],
    resource_type_field_name=None,
)
# Components emitted by the logs and sessions endpoints, plus null.
SERVER_VERSION = {
    "oneOf": [
        {"$ref": "#/components/schemas/HabitLog"},
        {"$ref": "#/components/schemas/FocusSession"},
        {"type": "null"},
    ]
}


@extend_schema_field(SYNC_DATA)
class SyncDataField(serializers.DictField):
    pass


class SyncOperationSerializer(serializers.Serializer):
    entity = serializers.ChoiceField(choices=SYNC_ENTITIES)
    op = serializers.ChoiceField(choices=["upsert", "delete"])
    data = SyncDataField()  # type: ignore[assignment]


class SyncPushRequestSerializer(serializers.Serializer):
    """Operations are applied in order, each in its own transaction."""

    device_id = serializers.CharField(
        max_length=64, help_text="Opaque per-installation id, diagnostics only."
    )
    operations = SyncOperationSerializer(many=True, min_length=1, max_length=500)  # type: ignore[call-arg]


class SyncResultSerializer(serializers.Serializer):
    index = serializers.IntegerField(min_value=0)
    entity = serializers.ChoiceField(choices=SYNC_ENTITIES)
    id = serializers.UUIDField()
    status = serializers.ChoiceField(choices=["applied", "duplicate", "conflict", "rejected"])
    code = serializers.ChoiceField(choices=ERROR_CODES, allow_null=True)
    errors = serializers.DictField(allow_null=True)  # type: ignore[assignment]
    clock_skew = serializers.BooleanField()
    server_version = serializers.SerializerMethodField()

    @extend_schema_field(SERVER_VERSION)
    def get_server_version(self, obj: dict[str, Any]) -> dict[str, Any] | None:
        row = obj["server_version"]
        if row is None:
            return None
        if obj["entity"] == "habit_log":
            return HabitLogSerializer(row).data
        return FocusSessionSerializer(row).data


class SyncPushResponseSerializer(serializers.Serializer):
    results = SyncResultSerializer(many=True)
    cursor = serializers.CharField()


class SyncChangeSerializer(serializers.Serializer):
    entity = serializers.ChoiceField(choices=PULL_ENTITIES)
    id = serializers.UUIDField()
    op = serializers.ChoiceField(choices=["upsert", "delete"])
    change_seq = serializers.IntegerField()
    data = serializers.DictField(  # type: ignore[assignment]
        allow_null=True,
        help_text="The resource as returned by its REST endpoint; null for deletes.",
    )


class SyncPullResponseSerializer(serializers.Serializer):
    changes = SyncChangeSerializer(many=True)
    next_cursor = serializers.CharField()
    has_more = serializers.BooleanField()


class SyncPullQuerySerializer(serializers.Serializer):
    cursor = serializers.CharField(required=False)
    limit = serializers.IntegerField(min_value=1, max_value=1000, default=500)

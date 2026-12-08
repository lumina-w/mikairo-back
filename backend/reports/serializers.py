from typing import Any

from rest_framework import serializers

from core.enums import Frequency, HabitKind, Unit
from reports.models import WeeklyReport


def _amount(**kwargs: Any) -> serializers.FloatField:
    return serializers.FloatField(allow_null=True, min_value=0, max_value=99999999.99, **kwargs)


class FocusMinutesSerializer(serializers.Serializer):
    planned_minutes = serializers.IntegerField(min_value=0)
    timer_minutes = serializers.IntegerField(min_value=0)
    manual_minutes = serializers.IntegerField(min_value=0)


class WeeklyReportHabitSerializer(serializers.Serializer):
    habit = serializers.UUIDField()
    title = serializers.CharField()
    kind = serializers.ChoiceField(choices=HabitKind.choices)
    unit = serializers.ChoiceField(choices=Unit.choices)
    frequency = serializers.ChoiceField(choices=Frequency.choices)
    minimum = _amount()
    target = _amount()
    total_value = _amount()
    daily_average = _amount()
    met_minimum = serializers.BooleanField()
    met_target = serializers.BooleanField()
    clean_days = serializers.IntegerField(allow_null=True, min_value=0)
    due_days = serializers.IntegerField(allow_null=True, min_value=0)
    protected_by_freeze = serializers.BooleanField()
    best_streak = serializers.IntegerField(min_value=0)
    focus = FocusMinutesSerializer(allow_null=True)


class WeeklyReportSummarySerializer(serializers.Serializer):
    habits_due = serializers.IntegerField(min_value=0)
    habits_met = serializers.IntegerField(min_value=0)
    habits_met_target = serializers.IntegerField(min_value=0)
    timer_minutes = serializers.IntegerField(min_value=0)
    manual_minutes = serializers.IntegerField(min_value=0)
    planned_minutes = serializers.IntegerField(min_value=0)
    coins_earned = serializers.IntegerField(min_value=0)
    freezes_used = serializers.IntegerField(min_value=0)
    best_streak = serializers.IntegerField(min_value=0)
    days_due = serializers.IntegerField(min_value=0)
    days_met = serializers.IntegerField(min_value=0)


class WeeklyReportPayloadSerializer(serializers.Serializer):
    summary = WeeklyReportSummarySerializer()
    habits = WeeklyReportHabitSerializer(many=True)


class WeeklyReportSerializer(serializers.ModelSerializer):
    payload = WeeklyReportPayloadSerializer()

    class Meta:
        model = WeeklyReport
        fields = [
            "id",
            "week_start",
            "week_end",
            "week_number",
            "payload",
            "generated_at",
            "read_at",
        ]
        read_only_fields = fields


class WeeklyReportListItemSerializer(serializers.ModelSerializer):
    habits_due = serializers.SerializerMethodField()
    habits_met = serializers.SerializerMethodField()

    class Meta:
        model = WeeklyReport
        fields = [
            "id",
            "week_start",
            "week_end",
            "week_number",
            "habits_due",
            "habits_met",
            "generated_at",
            "read_at",
        ]
        read_only_fields = fields

    def get_habits_due(self, obj: WeeklyReport) -> int:
        return int(obj.payload["summary"]["habits_due"])

    def get_habits_met(self, obj: WeeklyReport) -> int:
        return int(obj.payload["summary"]["habits_met"])

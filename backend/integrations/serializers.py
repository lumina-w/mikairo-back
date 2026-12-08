from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from integrations.models import CalendarEventInstance, CalendarEventSeries, CalendarSource


class ConnectionSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    provider = serializers.ChoiceField(choices=["google"])
    account_email = serializers.EmailField()
    status = serializers.ChoiceField(choices=["active", "revoked", "error"])
    scopes = serializers.ListField(child=serializers.CharField())
    last_synced_at = serializers.DateTimeField(allow_null=True)
    last_error = serializers.CharField(allow_null=True)
    included_sources = serializers.IntegerField(min_value=0)
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class CalendarIntegrationSerializer(serializers.Serializer):
    connected = serializers.BooleanField()
    connection = ConnectionSerializer(allow_null=True)


class AuthorizationUrlSerializer(serializers.Serializer):
    authorization_url = serializers.URLField()


class SyncQueuedSerializer(serializers.Serializer):
    queued = serializers.BooleanField()


class CalendarSourceSerializer(serializers.ModelSerializer):
    color = serializers.CharField(allow_null=True)
    linked_habits = serializers.SerializerMethodField()
    events_this_week = serializers.SerializerMethodField()

    class Meta:
        model = CalendarSource
        fields = [
            "id",
            "name",
            "color",
            "is_primary",
            "included",
            "linked_habits",
            "events_this_week",
            "updated_at",
        ]
        read_only_fields = fields

    def get_events_this_week(self, obj: CalendarSource) -> int:
        from integrations.selectors.calendar import events_this_week

        return events_this_week(obj)

    def get_linked_habits(self, obj: CalendarSource) -> int:
        from habits.models import Habit

        series_ids = obj.series.values_list("id", flat=True)
        return Habit.objects.live().filter(calendar_series_id__in=series_ids).count()


class CalendarSourceUpdateSerializer(serializers.Serializer):
    included = serializers.BooleanField()


class NextInstanceSerializer(serializers.Serializer):
    start_at = serializers.DateTimeField()
    end_at = serializers.DateTimeField()


class CalendarSeriesSerializer(serializers.ModelSerializer):
    source = serializers.UUIDField(source="source_id")  # type: ignore[assignment]
    source_name = serializers.CharField(source="source.name")
    recurrence = serializers.CharField(allow_null=True)
    next_instance = serializers.SerializerMethodField()
    linked_habits = serializers.SerializerMethodField()

    class Meta:
        model = CalendarEventSeries
        fields = [
            "id",
            "source",
            "source_name",
            "title",
            "recurrence",
            "is_recurring",
            "is_active",
            "next_instance",
            "linked_habits",
        ]
        read_only_fields = fields

    @extend_schema_field(NextInstanceSerializer(allow_null=True))
    def get_next_instance(self, obj: CalendarEventSeries) -> dict | None:
        from django.utils import timezone

        nxt = (
            obj.instances.filter(end_at__gte=timezone.now())
            .exclude(status="cancelled")
            .order_by("start_at")
            .first()
        )
        return NextInstanceSerializer(nxt).data if nxt else None

    def get_linked_habits(self, obj: CalendarEventSeries) -> list[str]:
        return [str(i) for i in self.context.get("links", {}).get(obj.id, [])]


class CalendarEventInstanceSerializer(serializers.ModelSerializer):
    series = serializers.UUIDField(source="series_id")
    linked_habits = serializers.SerializerMethodField()

    class Meta:
        model = CalendarEventInstance
        fields = [
            "id",
            "series",
            "title",
            "start_at",
            "end_at",
            "is_all_day",
            "status",
            "linked_habits",
        ]
        read_only_fields = fields

    def get_linked_habits(self, obj: CalendarEventInstance) -> list[str]:
        links = self.context.get("links")
        if links is None:
            from integrations.services.links import linked_habit_ids

            links = linked_habit_ids([obj.series_id])
        return [str(i) for i in links.get(obj.series_id, [])]

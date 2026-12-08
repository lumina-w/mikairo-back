from rest_framework import serializers

from core import enums


class HealthSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["ok"])


class LimitsSerializer(serializers.Serializer):
    habit_title_max = serializers.IntegerField()
    habit_description_max = serializers.IntegerField()
    category_name_max = serializers.IntegerField()
    note_max = serializers.IntegerField()
    checkins_per_day_max = serializers.IntegerField()
    reminders_per_habit_max = serializers.IntegerField()
    import_max_bytes = serializers.IntegerField()
    import_max_rows = serializers.IntegerField()
    sync_max_operations = serializers.IntegerField()
    checkin_label_max = serializers.IntegerField()
    quick_adds_max = serializers.IntegerField()


class GamificationSettingsSerializer(serializers.Serializer):
    coins_per_minimum = serializers.IntegerField()
    coins_per_target = serializers.IntegerField()
    streak_freeze_price = serializers.IntegerField()
    streak_freeze_window_hours = serializers.IntegerField()
    streak_freeze_max_available = serializers.IntegerField()


class EnumsSerializer(serializers.Serializer):
    units = serializers.ListField(child=serializers.ChoiceField(choices=enums.Unit.choices))
    frequencies = serializers.ListField(
        child=serializers.ChoiceField(choices=enums.Frequency.choices)
    )
    habit_kinds = serializers.ListField(
        child=serializers.ChoiceField(choices=enums.HabitKind.choices)
    )
    link_types = serializers.ListField(
        child=serializers.ChoiceField(choices=enums.LinkType.choices)
    )
    category_colors = serializers.ListField(
        child=serializers.ChoiceField(choices=enums.CategoryColor.choices)
    )
    milestone_thresholds = serializers.ListField(
        child=serializers.ChoiceField(choices=[(t, str(t)) for t in enums.MILESTONE_THRESHOLDS])
    )
    locales = serializers.ListField(
        child=serializers.ChoiceField(choices=[("es", "es"), ("en", "en")])
    )
    themes = serializers.ListField(
        child=serializers.ChoiceField(
            choices=[("light", "light"), ("dark", "dark"), ("system", "system")]
        )
    )
    notification_types = serializers.ListField(
        child=serializers.ChoiceField(choices=enums.NotificationType.choices)
    )
    limits = LimitsSerializer()
    gamification = GamificationSettingsSerializer()
    privacy_policy_version = serializers.CharField(min_length=1)

from rest_framework import serializers

from gamification.models import CoinReason, CoinTransaction, FreezeStatus, StreakFreeze
from tracking.serializers import PeriodResultSerializer


class WalletSerializer(serializers.Serializer):
    balance = serializers.IntegerField(min_value=0)
    available_freezes = serializers.IntegerField(min_value=0)
    streak_freeze_price = serializers.IntegerField()
    streak_freeze_max_available = serializers.IntegerField()
    coins_per_minimum = serializers.IntegerField()
    coins_per_target = serializers.IntegerField()


class CoinTransactionSerializer(serializers.ModelSerializer):
    reason = serializers.ChoiceField(choices=CoinReason.choices)
    habit = serializers.UUIDField(source="habit_id", allow_null=True)
    period_start = serializers.DateField(allow_null=True)
    streak_freeze = serializers.UUIDField(source="streak_freeze_id", allow_null=True)
    balance_after = serializers.IntegerField(min_value=0)

    class Meta:
        model = CoinTransaction
        fields = [
            "id",
            "amount",
            "reason",
            "habit",
            "period_start",
            "streak_freeze",
            "balance_after",
            "created_at",
        ]
        read_only_fields = fields


class StreakFreezeSerializer(serializers.ModelSerializer):
    status = serializers.ChoiceField(choices=FreezeStatus.choices)
    used_on_habit = serializers.UUIDField(source="used_on_habit_id", allow_null=True)
    used_for_period_start = serializers.DateField(allow_null=True)
    used_at = serializers.DateTimeField(allow_null=True)

    class Meta:
        model = StreakFreeze
        fields = [
            "id",
            "status",
            "purchased_at",
            "used_on_habit",
            "used_for_period_start",
            "used_at",
        ]
        read_only_fields = fields


class StreakFreezePurchaseSerializer(serializers.Serializer):
    freeze = StreakFreezeSerializer()
    wallet = WalletSerializer()


class StreakFreezeApplySerializer(serializers.Serializer):
    period_start = serializers.DateField()


class StreakFreezeAppliedSerializer(serializers.Serializer):
    period = PeriodResultSerializer()
    freeze = StreakFreezeSerializer()
    current_streak = serializers.IntegerField(min_value=0)

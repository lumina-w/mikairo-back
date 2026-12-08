from rest_framework import serializers

from accounts.models import DataExport, Locale, Theme, User
from accounts.validators import validate_timezone


class UserSerializer(serializers.ModelSerializer):
    has_password = serializers.SerializerMethodField()
    sensitive_data_consent = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "display_name",
            "locale",
            "timezone",
            "week_start_day",
            "theme",
            "email_verified",
            "has_password",
            "sensitive_data_consent",
            "onboarding_completed_at",
            "notify_focus_phase_end",
            "notify_weekly_report",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_has_password(self, obj: User) -> bool:
        return obj.has_usable_password()

    def get_sensitive_data_consent(self, obj: User) -> bool:
        return obj.sensitive_data_consent_at is not None


class UserUpdateSerializer(serializers.Serializer):
    display_name = serializers.CharField(min_length=1, max_length=80, required=False)
    locale = serializers.ChoiceField(choices=Locale.choices, required=False)
    timezone = serializers.CharField(max_length=64, required=False, validators=[validate_timezone])
    week_start_day = serializers.IntegerField(min_value=0, max_value=6, required=False)
    theme = serializers.ChoiceField(choices=Theme.choices, required=False)
    sensitive_data_consent = serializers.BooleanField(required=False)
    onboarding_completed = serializers.BooleanField(required=False)
    notify_focus_phase_end = serializers.BooleanField(required=False)
    notify_weekly_report = serializers.BooleanField(required=False)
    updated_at = serializers.DateTimeField(required=False, write_only=True)


class AccountDeletionRequestSerializer(serializers.Serializer):
    confirm_email = serializers.EmailField()


class AccountDeletionSerializer(serializers.Serializer):
    deleted_at = serializers.DateTimeField()
    purge_after = serializers.DateTimeField()


class AccountRestoreSerializer(serializers.Serializer):
    purge_after = serializers.DateTimeField()


class DataExportSerializer(serializers.ModelSerializer):
    class Meta:
        model = DataExport
        fields = ["id", "status", "size_bytes", "created_at", "ready_at", "expires_at"]
        read_only_fields = fields


class CsrfTokenSerializer(serializers.Serializer):
    csrf_token = serializers.CharField()

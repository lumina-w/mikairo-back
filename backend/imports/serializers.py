from rest_framework import serializers

from core.enums import Frequency, HabitKind, Unit
from imports.models import ImportJob, ImportStatus


class ImportRowErrorSerializer(serializers.Serializer):
    row = serializers.IntegerField(min_value=1)
    field = serializers.CharField(allow_null=True)
    code = serializers.CharField()
    message = serializers.CharField()


class ImportPreviewRowSerializer(serializers.Serializer):
    row = serializers.IntegerField()
    valid = serializers.BooleanField()
    title = serializers.CharField(allow_null=True)
    kind = serializers.ChoiceField(choices=HabitKind.choices, allow_null=True)
    category = serializers.CharField(allow_null=True)
    unit = serializers.ChoiceField(choices=Unit.choices, allow_null=True)
    frequency = serializers.ChoiceField(choices=Frequency.choices, allow_null=True)


class ImportJobSerializer(serializers.ModelSerializer):
    status = serializers.ChoiceField(choices=ImportStatus.choices)
    errors = ImportRowErrorSerializer(many=True)  # type: ignore[assignment]
    preview = ImportPreviewRowSerializer(many=True, max_length=500)  # type: ignore[call-arg]
    created_ids = serializers.ListField(child=serializers.UUIDField())

    class Meta:
        model = ImportJob
        fields = [
            "id",
            "status",
            "total_rows",
            "valid_rows",
            "errors",
            "preview",
            "created_ids",
            "created_at",
            "expires_at",
        ]
        read_only_fields = fields


class ImportUploadSerializer(serializers.Serializer):
    file = serializers.FileField()


class ImportConfirmSerializer(serializers.Serializer):
    mode = serializers.ChoiceField(choices=["all", "valid_only"])

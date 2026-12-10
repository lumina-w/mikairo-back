from rest_framework import serializers

from categories.models import Category
from core.enums import CategoryColor


class CategorySerializer(serializers.ModelSerializer):
    habits_count = serializers.IntegerField(read_only=True, min_value=0)

    class Meta:
        model = Category
        fields = ["id", "name", "color", "sort_order", "habits_count", "created_at", "updated_at"]
        read_only_fields = fields


class CategoryInputSerializer(serializers.Serializer):
    name = serializers.CharField(min_length=1, max_length=40)
    color = serializers.ChoiceField(choices=CategoryColor.choices)
    sort_order = serializers.IntegerField(required=False)


class CategoryUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(min_length=1, max_length=40, required=False)
    color = serializers.ChoiceField(choices=CategoryColor.choices, required=False)
    sort_order = serializers.IntegerField(required=False)
    updated_at = serializers.DateTimeField(required=False, write_only=True)

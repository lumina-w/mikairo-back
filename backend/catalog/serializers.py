"""Request validation serializers for internal catalog write endpoints (ADR 0016)."""

import re
from typing import Any

from rest_framework import serializers

from catalog.models import (
    CODE_REGEX,
    BillingInterval,
    CurrencyCode,
    FaqCategory,
    FaqSurface,
    FeatureStatus,
    LimitValueType,
    PlanStatus,
    PricingMode,
    ProductAvailability,
)

CODE_RE = re.compile(CODE_REGEX)
MONEY_RE = re.compile(r"^[0-9]+\.[0-9]{2}$")
WHATSAPP_RE = re.compile(r"^[0-9]{8,15}$")


class StrictSerializer(serializers.Serializer):
    """Reject unknown keys (`additionalProperties: false` in OpenAPI)."""

    def to_internal_value(self, data: Any) -> Any:
        if isinstance(data, dict):
            unknown = set(data.keys()) - set(self.fields.keys())
            if unknown:
                raise serializers.ValidationError(
                    {key: ["Unknown field."] for key in sorted(unknown)}
                )
        return super().to_internal_value(data)


class ResourceCodeField(serializers.CharField):
    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("min_length", 2)
        kwargs.setdefault("max_length", 64)
        super().__init__(**kwargs)

    def to_internal_value(self, data: Any) -> str:
        value = super().to_internal_value(data)
        if not CODE_RE.match(value):
            raise serializers.ValidationError(
                "Must be snake_case lowercase alphanumeric (e.g. habit_tracking)."
            )
        return value


class LocalizedTextSerializer(StrictSerializer):
    es = serializers.CharField(min_length=1, trim_whitespace=False)
    en = serializers.CharField(min_length=1, trim_whitespace=False)


class ValueItemSerializer(StrictSerializer):
    code = ResourceCodeField()
    title = LocalizedTextSerializer()
    description = LocalizedTextSerializer()


class ValuePropositionSerializer(StrictSerializer):
    headline = LocalizedTextSerializer()
    subheadline = LocalizedTextSerializer()
    differentiators = ValueItemSerializer(many=True)
    audiences = ValueItemSerializer(many=True)


class AnnouncementSerializer(StrictSerializer):
    is_active = serializers.BooleanField()
    text = LocalizedTextSerializer()
    cta_label = LocalizedTextSerializer(required=False, allow_null=True, default=None)
    cta_url = serializers.URLField(required=False, allow_null=True, default=None)


class InternalProductPatchSerializer(StrictSerializer):
    availability = serializers.ChoiceField(choices=ProductAvailability.choices, required=False)
    waitlist_url = serializers.URLField(required=False, allow_null=True)
    support_email = serializers.EmailField(required=False)
    contact_whatsapp = serializers.CharField(required=False, allow_null=True)
    tagline = LocalizedTextSerializer(required=False)
    summary = LocalizedTextSerializer(required=False)
    value_proposition = ValuePropositionSerializer(required=False)
    announcement = AnnouncementSerializer(required=False, allow_null=True)

    def validate_contact_whatsapp(self, value: str | None) -> str | None:
        if value is None:
            return None
        if not WHATSAPP_RE.match(value):
            raise serializers.ValidationError("Must be 8 to 15 digits.")
        return value


class InternalFeatureWriteSerializer(StrictSerializer):
    code = ResourceCodeField()
    category = ResourceCodeField()
    status = serializers.ChoiceField(choices=FeatureStatus.choices)
    is_highlighted = serializers.BooleanField(required=False, default=False)
    sort_order = serializers.IntegerField(min_value=0, required=False, default=100)
    name = LocalizedTextSerializer()
    summary = LocalizedTextSerializer()
    description = LocalizedTextSerializer()
    docs_path = serializers.CharField(max_length=200, required=False, allow_null=True, default=None)


class InternalFeaturePatchSerializer(StrictSerializer):
    category = ResourceCodeField(required=False)
    status = serializers.ChoiceField(choices=FeatureStatus.choices, required=False)
    is_highlighted = serializers.BooleanField(required=False)
    sort_order = serializers.IntegerField(min_value=0, required=False)
    name = LocalizedTextSerializer(required=False)
    summary = LocalizedTextSerializer(required=False)
    description = LocalizedTextSerializer(required=False)
    docs_path = serializers.CharField(max_length=200, required=False, allow_null=True)


class DecimalMoneyField(serializers.CharField):
    def to_internal_value(self, data: Any) -> str:
        if not isinstance(data, str):
            raise serializers.ValidationError("Must be a decimal string with two decimals.")
        value = super().to_internal_value(data)
        if not MONEY_RE.match(value):
            raise serializers.ValidationError("Must match ^[0-9]+\\.[0-9]{2}$ (e.g. 29900.00).")
        return value


class PlanPriceSerializer(StrictSerializer):
    currency = serializers.ChoiceField(choices=CurrencyCode.choices)
    interval = serializers.ChoiceField(choices=BillingInterval.choices)
    amount = DecimalMoneyField()
    launch_amount = DecimalMoneyField(allow_null=True)


class PlanLimitSerializer(StrictSerializer):
    key = ResourceCodeField()
    value = serializers.JSONField(allow_null=True)
    value_type = serializers.ChoiceField(choices=LimitValueType.choices)
    label = LocalizedTextSerializer()  # type: ignore[assignment]

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        value = attrs["value"]
        vtype = attrs["value_type"]
        if value is not None:
            if vtype == LimitValueType.INTEGER and (
                isinstance(value, bool) or not isinstance(value, int)
            ):
                raise serializers.ValidationError({"value": ["Must be an integer or null."]})
            if vtype == LimitValueType.BOOLEAN and not isinstance(value, bool):
                raise serializers.ValidationError({"value": ["Must be a boolean or null."]})
            if vtype == LimitValueType.STRING and not isinstance(value, str):
                raise serializers.ValidationError({"value": ["Must be a string or null."]})
        return attrs


class InternalPlanWriteSerializer(StrictSerializer):
    code = ResourceCodeField()
    status = serializers.ChoiceField(choices=PlanStatus.choices)
    is_featured = serializers.BooleanField(required=False, default=False)
    sort_order = serializers.IntegerField(min_value=0, required=False, default=100)
    name = LocalizedTextSerializer()
    description = LocalizedTextSerializer()
    badge = LocalizedTextSerializer(required=False, allow_null=True, default=None)
    pricing_mode = serializers.ChoiceField(choices=PricingMode.choices)
    prices = PlanPriceSerializer(many=True)
    limits = PlanLimitSerializer(many=True)
    feature_codes = serializers.ListField(child=ResourceCodeField())
    cta_label = LocalizedTextSerializer()


class InternalPlanPatchSerializer(StrictSerializer):
    status = serializers.ChoiceField(choices=PlanStatus.choices, required=False)
    is_featured = serializers.BooleanField(required=False)
    sort_order = serializers.IntegerField(min_value=0, required=False)
    name = LocalizedTextSerializer(required=False)
    description = LocalizedTextSerializer(required=False)
    badge = LocalizedTextSerializer(required=False, allow_null=True)
    pricing_mode = serializers.ChoiceField(choices=PricingMode.choices, required=False)
    prices = PlanPriceSerializer(many=True, required=False)
    limits = PlanLimitSerializer(many=True, required=False)
    feature_codes = serializers.ListField(child=ResourceCodeField(), required=False)
    cta_label = LocalizedTextSerializer(required=False)


class InternalFaqWriteSerializer(StrictSerializer):
    code = ResourceCodeField()
    category = serializers.ChoiceField(choices=FaqCategory.choices)
    surfaces = serializers.ListField(
        child=serializers.ChoiceField(choices=FaqSurface.choices), min_length=1
    )
    is_published = serializers.BooleanField(required=False, default=True)
    sort_order = serializers.IntegerField(min_value=0, required=False, default=100)
    question = LocalizedTextSerializer()
    answer = LocalizedTextSerializer()


class InternalFaqPatchSerializer(StrictSerializer):
    category = serializers.ChoiceField(choices=FaqCategory.choices, required=False)
    surfaces = serializers.ListField(
        child=serializers.ChoiceField(choices=FaqSurface.choices), min_length=1, required=False
    )
    is_published = serializers.BooleanField(required=False)
    sort_order = serializers.IntegerField(min_value=0, required=False)
    question = LocalizedTextSerializer(required=False)
    answer = LocalizedTextSerializer(required=False)

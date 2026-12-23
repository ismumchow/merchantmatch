from rest_framework import serializers

from .models import EnrichmentRequest

MAX_BATCH = 100
MAX_DESCRIPTOR_LEN = 255


class DescriptorField(serializers.CharField):
    def __init__(self, **kwargs):
        kwargs.setdefault("max_length", MAX_DESCRIPTOR_LEN)
        kwargs.setdefault("trim_whitespace", True)
        kwargs.setdefault("allow_blank", False)
        super().__init__(**kwargs)


class EnrichInputSerializer(serializers.Serializer):
    descriptor = DescriptorField()
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)


class BatchEnrichInputSerializer(serializers.Serializer):
    descriptors = serializers.ListField(
        child=DescriptorField(), min_length=1, max_length=MAX_BATCH, allow_empty=False
    )


class MerchantSummarySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    slug = serializers.CharField()
    category = serializers.CharField(source="category.name")


class EnrichmentRequestSerializer(serializers.ModelSerializer):
    merchant = MerchantSummarySerializer(allow_null=True)
    location = serializers.SerializerMethodField()
    confidence = serializers.FloatField()
    matched_alias = serializers.SerializerMethodField()

    class Meta:
        model = EnrichmentRequest
        fields = [
            "id",
            "raw_descriptor",
            "normalized_descriptor",
            "tokens_removed",
            "merchant",
            "matched_alias",
            "location",
            "method",
            "confidence",
            "latency_ms",
            "created_at",
        ]

    def get_location(self, obj):
        if obj.extracted_city or obj.extracted_state:
            return {"city": obj.extracted_city or None, "state": obj.extracted_state or None}
        if obj.merchant is not None and obj.merchant.state:
            return {"city": obj.merchant.city or None, "state": obj.merchant.state}
        return None

    def get_matched_alias(self, obj):
        return getattr(obj, "matched_alias", None)


class OverviewQuerySerializer(serializers.Serializer):
    since = serializers.DateTimeField(required=False)


class DailyQuerySerializer(serializers.Serializer):
    days = serializers.IntegerField(required=False, min_value=1, max_value=365, default=30)


class UnmatchedQuerySerializer(serializers.Serializer):
    limit = serializers.IntegerField(required=False, min_value=1, max_value=500, default=50)


class ConfirmInputSerializer(serializers.Serializer):
    merchant_id = serializers.IntegerField(min_value=1)

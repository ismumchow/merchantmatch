from rest_framework import serializers

from .models import Merchant


class MerchantSerializer(serializers.ModelSerializer):
    category = serializers.CharField(source="category.name")

    class Meta:
        model = Merchant
        fields = ["id", "name", "slug", "category", "city", "state"]


class MerchantDetailSerializer(MerchantSerializer):
    aliases = serializers.SlugRelatedField(slug_field="alias", many=True, read_only=True)

    class Meta(MerchantSerializer.Meta):
        fields = MerchantSerializer.Meta.fields + ["aliases", "created_at"]

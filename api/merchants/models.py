from django.contrib.postgres.indexes import GinIndex
from django.db import models


class Category(models.Model):
    name = models.CharField(max_length=64, unique=True)
    slug = models.SlugField(max_length=64, unique=True)

    class Meta:
        verbose_name_plural = "categories"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Merchant(models.Model):
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="merchants")
    # National brands have no single location; local ones do.
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=2, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            # Composite index backing keyset pagination ordered by (name, id).
            models.Index(fields=["name", "id"], name="merchant_name_id_idx"),
        ]

    def __str__(self) -> str:
        return self.name


class MerchantAlias(models.Model):
    """A normalized form a merchant appears as on card statements.

    `alias` is stored exactly as `enrichment.normalizer.normalize` would emit it so
    the exact-match tier can hit it via the unique B-tree index. The GIN trigram
    index serves the fuzzy tier.
    """

    class Source(models.TextChoices):
        SEED = "seed", "Seed"
        LEARNED = "learned", "Learned"

    merchant = models.ForeignKey(Merchant, on_delete=models.CASCADE, related_name="aliases")
    alias = models.CharField(max_length=255, unique=True)
    source = models.CharField(max_length=16, choices=Source.choices, default=Source.SEED)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "merchant aliases"
        indexes = [
            GinIndex(fields=["alias"], name="alias_trgm_gin_idx", opclasses=["gin_trgm_ops"]),
        ]

    def __str__(self) -> str:
        return self.alias

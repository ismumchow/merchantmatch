from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class EnrichmentRequest(models.Model):
    """One enrichment call. The log drives the dashboard and the catalog-gap view."""

    class Method(models.TextChoices):
        EXACT = "exact", "Exact alias"
        TRIGRAM = "trigram", "Trigram similarity"
        CONFIRMED = "confirmed", "Confirmed by a human"
        UNMATCHED = "unmatched", "Unmatched"

    MATCHED_METHODS = (Method.EXACT, Method.TRIGRAM, Method.CONFIRMED)

    raw_descriptor = models.CharField(max_length=255)
    normalized_descriptor = models.CharField(max_length=255)
    extracted_city = models.CharField(max_length=100, blank=True)
    extracted_state = models.CharField(max_length=2, blank=True)
    tokens_removed = models.JSONField(default=list)
    amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    merchant = models.ForeignKey(
        "merchants.Merchant",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="requests",
    )
    method = models.CharField(max_length=16, choices=Method.choices)
    confidence = models.DecimalField(max_digits=4, decimal_places=3)
    latency_ms = models.PositiveIntegerField()
    api_key = models.ForeignKey(
        "core.ApiKey", on_delete=models.SET_NULL, null=True, blank=True, related_name="requests"
    )
    # default (not auto_now_add) so generated traffic can be spread over past days.
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [
            # Keyset pagination: newest first.
            models.Index(F("created_at").desc(), F("id").desc(), name="req_created_id_desc_idx"),
            # Daily stats: range on created_at, method read from the index (index-only scan).
            # Measured in docs/performance.md entry 4; (method, created_at) was the wrong order.
            models.Index(fields=["created_at", "method"], name="req_created_method_idx"),
            # Catalog-gap view: covering partial index so the top-unmatched query never
            # touches the heap (entry 5).
            models.Index(
                fields=["normalized_descriptor"],
                include=["id"],
                name="req_unmatched_norm_idx",
                condition=Q(method="unmatched") & ~Q(normalized_descriptor=""),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.raw_descriptor!r} -> {self.method}"

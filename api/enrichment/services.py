"""Application services: the enrich pipeline and the write side of the request log."""

import time
from datetime import datetime
from decimal import Decimal

from django.db import transaction

from core.models import ApiKey

from .matcher import MatchResult, match
from .models import EnrichmentRequest
from .normalizer import Normalized, normalize


def _run(raw: str) -> tuple[Normalized, MatchResult, int]:
    start = time.perf_counter()
    normalized = normalize(raw)
    result = match(normalized.text)
    latency_ms = int((time.perf_counter() - start) * 1000)
    return normalized, result, latency_ms


def _build(
    raw: str,
    *,
    amount: Decimal | None,
    api_key: ApiKey | None,
    created_at: datetime | None,
) -> EnrichmentRequest:
    normalized, result, latency_ms = _run(raw)
    row = EnrichmentRequest(
        raw_descriptor=raw,
        normalized_descriptor=normalized.text,
        extracted_city=normalized.city or "",
        extracted_state=normalized.state or "",
        tokens_removed=list(normalized.tokens_removed),
        amount=amount,
        merchant=result.merchant,
        method=result.method,
        confidence=Decimal(str(result.confidence)),
        latency_ms=latency_ms,
        api_key=api_key,
    )
    if created_at is not None:
        row.created_at = created_at
    # Not persisted; surfaced in the API response for the single-call path.
    row.matched_alias = result.matched_alias
    return row


def enrich(
    raw: str,
    *,
    amount: Decimal | None = None,
    api_key: ApiKey | None = None,
    created_at: datetime | None = None,
) -> EnrichmentRequest:
    row = _build(raw, amount=amount, api_key=api_key, created_at=created_at)
    row.save()
    return row


def enrich_batch(raws: list[str], *, api_key: ApiKey | None = None) -> list[EnrichmentRequest]:
    rows = [_build(raw, amount=None, api_key=api_key, created_at=None) for raw in raws]
    with transaction.atomic():
        EnrichmentRequest.objects.bulk_create(rows)
    return rows

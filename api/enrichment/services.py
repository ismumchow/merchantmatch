"""Application services: the enrich pipeline and the write side of the request log."""

import time
from datetime import datetime
from decimal import Decimal

from django.db import transaction

from core.models import ApiKey

from .matcher import MatchResult, match
from .models import EnrichmentRequest
from .normalizer import Normalized, normalize


def resolve(raw: str) -> tuple[Normalized, MatchResult]:
    """The whole read-only pipeline: normalize, then match. Nothing is written.

    This is the one place that decides what the matcher is asked, so production
    (`prepare`) and the eval harness (`evaluate`) measure the same thing.
    """
    normalized = normalize(raw)
    # Some merchants end in a word that is also a city ("MINT MOBILE"); give the exact
    # tier one shot at the phrase with the city re-attached.
    alternates = (f"{normalized.text} {normalized.city}",) if normalized.city else ()
    return normalized, match(normalized.text, alternates=alternates)


def _run(raw: str) -> tuple[Normalized, MatchResult, int]:
    start = time.perf_counter()
    normalized, result = resolve(raw)
    latency_ms = int((time.perf_counter() - start) * 1000)
    return normalized, result, latency_ms


def prepare(
    raw: str,
    *,
    amount: Decimal | None = None,
    api_key: ApiKey | None = None,
    created_at: datetime | None = None,
) -> EnrichmentRequest:
    """Run the pipeline and return an unsaved request row."""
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
    row = prepare(raw, amount=amount, api_key=api_key, created_at=created_at)
    row.save()
    return row


def enrich_batch(raws: list[str], *, api_key: ApiKey | None = None) -> list[EnrichmentRequest]:
    rows = [prepare(raw, api_key=api_key) for raw in raws]
    with transaction.atomic():
        EnrichmentRequest.objects.bulk_create(rows)
    return rows


def confirm(request_id: int, merchant_id: int) -> dict:
    """Record a human decision: this normalized descriptor belongs to this merchant.

    Learns (or corrects) the alias, then backfills every logged request with the same
    normalized text so the catalog-gap view and the historical match rate both move.
    Raises EnrichmentRequest.DoesNotExist / Merchant.DoesNotExist (views map to 404) and
    ValueError when the descriptor normalized to nothing.
    """
    from merchants.models import Merchant, MerchantAlias

    with transaction.atomic():
        req = EnrichmentRequest.objects.select_for_update().get(pk=request_id)
        merchant = Merchant.objects.get(pk=merchant_id)
        alias_text = req.normalized_descriptor
        if not alias_text:
            raise ValueError("descriptor normalizes to empty text; nothing to learn")
        MerchantAlias.objects.update_or_create(
            alias=alias_text,
            defaults={"merchant": merchant, "source": MerchantAlias.Source.LEARNED},
        )
        # Rows already attributed to this merchant (by any tier) are correct; leave them.
        updated = (
            EnrichmentRequest.objects.filter(normalized_descriptor=alias_text)
            .exclude(merchant=merchant)
            .update(
                merchant=merchant,
                method=EnrichmentRequest.Method.CONFIRMED,
                confidence=Decimal("1.000"),
            )
        )
    return {"updated": updated, "alias": alias_text, "merchant_id": merchant.id}

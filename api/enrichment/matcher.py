"""Two-tier merchant matching: exact alias on the B-tree, then trigram on the GIN index."""

from dataclasses import dataclass

from django.conf import settings
from django.contrib.postgres.search import TrigramSimilarity

from merchants.models import Merchant, MerchantAlias

from .models import EnrichmentRequest

Method = EnrichmentRequest.Method


@dataclass(frozen=True)
class MatchResult:
    merchant: Merchant | None
    method: str
    confidence: float
    matched_alias: str | None


UNMATCHED = MatchResult(merchant=None, method=Method.UNMATCHED, confidence=0.0, matched_alias=None)


def _exact(text: str) -> MatchResult | None:
    alias = MerchantAlias.objects.select_related("merchant").filter(alias=text).first()
    if alias is None:
        return None
    return MatchResult(
        merchant=alias.merchant, method=Method.EXACT, confidence=1.0, matched_alias=alias.alias
    )


def _trigram(text: str) -> MatchResult | None:
    # `trigram_similar` compiles to `alias % text`, which the GIN index serves using the
    # per-connection similarity threshold set in apps.py. We rank the survivors and only
    # accept the best one if it clears the stricter accept threshold.
    best = (
        MerchantAlias.objects.select_related("merchant")
        .filter(alias__trigram_similar=text)
        .annotate(score=TrigramSimilarity("alias", text))
        .order_by("-score", "id")
        .first()
    )
    if best is None or best.score < settings.MATCH_ACCEPT_THRESHOLD:
        return None
    return MatchResult(
        merchant=best.merchant,
        method=Method.TRIGRAM,
        confidence=round(float(best.score), 3),
        matched_alias=best.alias,
    )


def match(text: str) -> MatchResult:
    if not text:
        return UNMATCHED
    return _exact(text) or _trigram(text) or UNMATCHED

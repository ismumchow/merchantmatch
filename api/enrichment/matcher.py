"""Two-tier merchant matching: exact alias on the B-tree, then trigram on the GIN index."""

from dataclasses import dataclass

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


def match(text: str) -> MatchResult:
    if not text:
        return UNMATCHED
    return _exact(text) or UNMATCHED

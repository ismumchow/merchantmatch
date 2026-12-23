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


CANDIDATES = 5
MIN_PREFIX_ALIAS_LEN = 4


def _leads(text: str, alias: str) -> bool:
    """True when the alias is the whole leading phrase of the text, on a word boundary."""
    return len(alias) >= MIN_PREFIX_ALIAS_LEN and (text == alias or text.startswith(alias + " "))


def _trigram(text: str) -> MatchResult | None:
    # `trigram_similar` compiles to `alias % text`, which the GIN index serves using the
    # per-connection similarity threshold set in apps.py. We rank the survivors by
    # similarity, then apply one domain rule: the leading tokens of a descriptor name the
    # merchant of record ("DOORDASH CHIPOTLE" is a DoorDash charge), so an alias that is
    # the leading phrase wins over a longer alias with a higher raw score.
    candidates = list(
        MerchantAlias.objects.select_related("merchant")
        .filter(alias__trigram_similar=text)
        .annotate(score=TrigramSimilarity("alias", text))
        .order_by("-score", "id")[:CANDIDATES]
    )
    if not candidates:
        return None
    leading = [c for c in candidates if _leads(text, c.alias)]
    if leading:
        best = max(leading, key=lambda c: len(c.alias))
        # A leading alias is accepted on position, not score; report at least the accept
        # threshold so consumers filtering on confidence keep it.
        confidence = max(float(best.score), settings.MATCH_ACCEPT_THRESHOLD)
    else:
        best = candidates[0]
        if best.score < settings.MATCH_ACCEPT_THRESHOLD:
            return None
        confidence = float(best.score)
    return MatchResult(
        merchant=best.merchant,
        method=Method.TRIGRAM,
        confidence=round(confidence, 3),
        matched_alias=best.alias,
    )


def match(text: str, *, alternates: tuple[str, ...] = ()) -> MatchResult:
    """Resolve normalized text to a merchant.

    `alternates` are other exact-tier spellings worth one indexed lookup each before the
    fuzzy tier runs: the caller passes the text with its extracted city re-attached, because
    some merchants end in a word that is also a city ("MINT MOBILE", "ORANGE THEORY").
    """
    if not text:
        return UNMATCHED
    if hit := _exact(text):
        return hit
    for alt in alternates:
        if alt and alt != text and (hit := _exact(alt)):
            return hit
    return _trigram(text) or UNMATCHED

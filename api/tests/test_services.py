import pytest

from enrichment.models import EnrichmentRequest
from enrichment.services import enrich, enrich_batch


@pytest.mark.django_db
def test_enrich_logs_request_with_location(catalog):
    req = enrich("SQ *BLUE BOTTLE COF SAN FRANCISCO CA")
    assert req.pk is not None
    assert req.merchant == catalog["blue-bottle-coffee"]
    assert (req.method, req.extracted_city, req.extracted_state) == ("exact", "SAN FRANCISCO", "CA")
    assert req.latency_ms >= 0
    assert "SQ *" in req.tokens_removed


@pytest.mark.django_db
def test_enrich_batch_preserves_order_and_duplicates(catalog):
    reqs = enrich_batch(["UBER *TRIP", "ZZZZ QQQQ", "UBER *TRIP"])
    assert [r.method for r in reqs] == ["exact", "unmatched", "exact"]
    assert EnrichmentRequest.objects.count() == 3


@pytest.mark.django_db
def test_enrich_empty_normalized_text_is_logged_unmatched(catalog):
    req = enrich("#1234 4155551234 CA")
    assert req.method == "unmatched" and req.normalized_descriptor == ""
    assert req.extracted_state == "CA"

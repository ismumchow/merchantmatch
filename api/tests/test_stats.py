import pytest

from enrichment.models import EnrichmentRequest
from enrichment.services import enrich, enrich_batch


@pytest.mark.django_db
def test_overview_counts_confirmed_as_matched(auth_client, catalog):
    enrich_batch(["UBER *TRIP", "BLUE BOTTL COFFEE", "nope nope", "zzzz qqqq"])
    EnrichmentRequest.objects.filter(raw_descriptor="zzzz qqqq").update(
        method="confirmed", merchant=catalog["uber"], confidence=1
    )
    body = auth_client.get("/api/v1/stats/overview/").json()
    assert body["total"] == 4 and body["matched"] == 3 and body["match_rate"] == 0.75
    assert body["by_method"] == {"exact": 1, "trigram": 1, "confirmed": 1, "unmatched": 1}
    assert body["p95_latency_ms"] >= body["avg_latency_ms"] >= 0


@pytest.mark.django_db
def test_overview_empty(auth_client):
    body = auth_client.get("/api/v1/stats/overview/").json()
    assert body["total"] == 0 and body["match_rate"] == 0.0
    assert body["by_method"] == {"exact": 0, "trigram": 0, "confirmed": 0, "unmatched": 0}


@pytest.mark.django_db
def test_overview_since_filters(auth_client, catalog):
    enrich("SPOTIFY")
    assert (
        auth_client.get("/api/v1/stats/overview/?since=2999-01-01T00:00:00Z").json()["total"] == 0
    )
    assert auth_client.get("/api/v1/stats/overview/?since=nope").status_code == 400


@pytest.mark.django_db
def test_daily_and_unmatched(auth_client, catalog):
    enrich("nope nope")
    enrich("nope nope")
    enrich("other junk")
    daily = auth_client.get("/api/v1/stats/daily/?days=7").json()
    assert len(daily) == 1 and daily[0]["total"] == 3 and daily[0]["match_rate"] == 0.0
    assert set(daily[0]) == {"day", "total", "matched", "match_rate"}
    top = auth_client.get("/api/v1/stats/unmatched/?limit=10").json()
    assert top[0]["normalized_descriptor"] == "NOPE NOPE" and top[0]["count"] == 2
    latest = EnrichmentRequest.objects.filter(raw_descriptor="nope nope").latest("id")
    assert top[0]["latest_request_id"] == latest.id
    assert top[0]["sample_raw"] == "nope nope"


@pytest.mark.django_db
def test_p95_latency_is_over_the_whole_population(auth_client, catalog):
    # 96 fast exact matches and 4 slow unmatched ones: the true p95 is 1 ms, not 20 ms.
    rows = [
        EnrichmentRequest(
            raw_descriptor="UBER",
            normalized_descriptor="UBER",
            merchant=catalog["uber"],
            method="exact",
            confidence=1,
            latency_ms=1,
        )
        for _ in range(96)
    ] + [
        EnrichmentRequest(
            raw_descriptor="zz",
            normalized_descriptor="ZZ",
            method="unmatched",
            confidence=0,
            latency_ms=20,
        )
        for _ in range(4)
    ]
    EnrichmentRequest.objects.bulk_create(rows)
    body = auth_client.get("/api/v1/stats/overview/").json()
    assert body["p95_latency_ms"] == 1.0
    assert body["avg_latency_ms"] == pytest.approx(1.76)

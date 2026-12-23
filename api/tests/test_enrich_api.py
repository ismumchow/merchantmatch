import pytest

from enrichment.models import EnrichmentRequest


@pytest.mark.django_db
def test_enrich_endpoint(auth_client, catalog):
    resp = auth_client.post(
        "/api/v1/enrich/",
        {"descriptor": "SQ *BLUE BOTTLE COF SAN FRANCISCO CA", "amount": "4.75"},
        format="json",
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["merchant"]["slug"] == "blue-bottle-coffee"
    assert body["merchant"]["category"] == "Coffee"
    assert body["location"] == {"city": "SAN FRANCISCO", "state": "CA"}
    assert body["method"] == "exact" and body["confidence"] == 1.0
    assert "SQ *" in body["tokens_removed"]
    assert EnrichmentRequest.objects.get().amount == 4.75


@pytest.mark.django_db
def test_enrich_unmatched_has_null_merchant_and_location(auth_client, catalog):
    body = auth_client.post("/api/v1/enrich/", {"descriptor": "zzzz qqqq"}, format="json").json()
    assert body["merchant"] is None and body["location"] is None and body["method"] == "unmatched"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "payload", [{"descriptor": ""}, {"descriptor": "   "}, {"descriptor": "X" * 256}, {}]
)
def test_enrich_rejects_bad_descriptor_without_logging(auth_client, catalog, payload):
    resp = auth_client.post("/api/v1/enrich/", payload, format="json")
    assert resp.status_code == 400 and "descriptor" in resp.json()
    assert EnrichmentRequest.objects.count() == 0


@pytest.mark.django_db
def test_batch_limit(auth_client, catalog):
    resp = auth_client.post("/api/v1/enrich/batch/", {"descriptors": ["X"] * 101}, format="json")
    assert resp.status_code == 400


@pytest.mark.django_db
def test_batch_ok(auth_client, catalog):
    resp = auth_client.post(
        "/api/v1/enrich/batch/", {"descriptors": ["UBER *TRIP", "nope nope"]}, format="json"
    )
    assert resp.status_code == 201
    assert [r["method"] for r in resp.json()] == ["exact", "unmatched"]


@pytest.mark.django_db
def test_enrich_records_api_key(auth_client, api_key, catalog):
    auth_client.post("/api/v1/enrich/", {"descriptor": "SPOTIFY"}, format="json")
    assert EnrichmentRequest.objects.get().api_key == api_key[0]

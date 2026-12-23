import pytest

from enrichment.models import EnrichmentRequest
from enrichment.services import enrich, enrich_batch
from merchants.models import MerchantAlias


@pytest.mark.django_db
def test_confirm_learns_alias_and_backfills(auth_client, catalog):
    reqs = enrich_batch(["BLU BTTL", "BLU BTTL", "BLU BTTL"])
    assert all(r.method == "unmatched" for r in reqs)
    m = catalog["blue-bottle-coffee"]
    url = f"/api/v1/enrich/{reqs[-1].id}/confirm/"
    resp = auth_client.post(url, {"merchant_id": m.id}, format="json")
    assert resp.status_code == 200
    assert resp.json() == {"updated": 3, "alias": "BLU BTTL", "merchant_id": m.id}
    assert EnrichmentRequest.objects.filter(method="confirmed", merchant=m).count() == 3
    assert EnrichmentRequest.objects.filter(method="confirmed", confidence=1).count() == 3
    assert MerchantAlias.objects.get(alias="BLU BTTL").source == "learned"
    assert enrich("BLU BTTL").method == "exact"
    # idempotent: nothing left to update, still a 200
    again = auth_client.post(url, {"merchant_id": m.id}, format="json")
    assert again.status_code == 200 and again.json()["updated"] == 0


@pytest.mark.django_db
def test_confirm_reassigns_wrong_alias(auth_client, catalog):
    req = enrich("UBER EATS")
    assert req.merchant == catalog["uber-eats"]
    resp = auth_client.post(
        f"/api/v1/enrich/{req.id}/confirm/", {"merchant_id": catalog["uber"].id}, format="json"
    )
    assert resp.status_code == 200 and resp.json()["updated"] == 1
    alias = MerchantAlias.objects.get(alias="UBER EATS")
    assert alias.merchant == catalog["uber"] and alias.source == "learned"
    assert enrich("UBER EATS").merchant == catalog["uber"]


@pytest.mark.django_db
def test_confirm_404s_and_400s(auth_client, catalog):
    req = enrich("nope nope")
    url = f"/api/v1/enrich/{req.id}/confirm/"
    aliases_before = MerchantAlias.objects.count()
    assert auth_client.post(url, {"merchant_id": 999999}, format="json").status_code == 404
    req.refresh_from_db()
    assert req.method == "unmatched" and req.merchant is None
    assert MerchantAlias.objects.count() == aliases_before
    assert auth_client.post(url, {}, format="json").status_code == 400
    assert (
        auth_client.post(
            "/api/v1/enrich/999999/confirm/", {"merchant_id": catalog["uber"].id}, format="json"
        ).status_code
        == 404
    )
    empty = enrich("#1234 4155551234 CA")
    resp = auth_client.post(
        f"/api/v1/enrich/{empty.id}/confirm/", {"merchant_id": catalog["uber"].id}, format="json"
    )
    assert resp.status_code == 400
    assert EnrichmentRequest.objects.filter(method="confirmed").count() == 0


@pytest.mark.django_db
def test_confirm_long_descriptor_learns_full_alias(auth_client, catalog):
    raw = "X" * 252
    req = enrich(raw)
    assert req.method == "unmatched"
    resp = auth_client.post(
        f"/api/v1/enrich/{req.id}/confirm/", {"merchant_id": catalog["uber"].id}, format="json"
    )
    assert resp.status_code == 200, resp.content
    assert MerchantAlias.objects.filter(alias=raw, merchant=catalog["uber"]).exists()
    assert enrich(raw).method == "exact"

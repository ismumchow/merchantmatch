import pytest

from enrichment.services import enrich_batch


@pytest.mark.django_db
def test_merchant_search(auth_client, catalog):
    body = auth_client.get("/api/v1/merchants/?q=blue botle").json()
    assert body["results"][0]["slug"] == "blue-bottle-coffee"
    assert body["next_cursor"] is None
    # one row per merchant even when several aliases match
    assert [m["slug"] for m in body["results"]].count("blue-bottle-coffee") == 1


@pytest.mark.django_db
def test_merchant_list_shape(auth_client, catalog):
    body = auth_client.get("/api/v1/merchants/?limit=2").json()
    assert set(body["results"][0]) == {"id", "name", "slug", "category", "city", "state"}
    assert body["results"][0]["category"] == "Coffee"


@pytest.mark.django_db
def test_merchant_detail_has_aliases(auth_client, catalog):
    m = catalog["uber"]
    body = auth_client.get(f"/api/v1/merchants/{m.id}/").json()
    assert set(body["aliases"]) == {"UBER TRIP", "UBER"}
    assert auth_client.get("/api/v1/merchants/999999/").status_code == 404


@pytest.mark.django_db
def test_requests_newest_first_and_filter(auth_client, catalog):
    enrich_batch(["UBER *TRIP", "nope nope", "SPOTIFY"])
    body = auth_client.get("/api/v1/requests/").json()
    assert [r["raw_descriptor"] for r in body["results"]] == ["SPOTIFY", "nope nope", "UBER *TRIP"]
    body = auth_client.get("/api/v1/requests/?method=unmatched").json()
    assert [r["raw_descriptor"] for r in body["results"]] == ["nope nope"]
    assert auth_client.get("/api/v1/requests/?method=bogus").status_code == 400


@pytest.mark.django_db
def test_requests_paginate_by_cursor(auth_client, catalog):
    enrich_batch([f"SPOTIFY {i}" for i in range(5)])
    first = auth_client.get("/api/v1/requests/?limit=2").json()
    second = auth_client.get(f"/api/v1/requests/?limit=2&cursor={first['next_cursor']}").json()
    ids = [r["id"] for r in first["results"] + second["results"]]
    assert len(ids) == 4 and ids == sorted(ids, reverse=True)

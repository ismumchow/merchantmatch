import base64

import pytest

from merchants.models import Category, Merchant


@pytest.mark.django_db
def test_walks_all_rows_without_gaps_or_dupes(auth_client, catalog):
    cat = Category.objects.get(slug="coffee")
    Merchant.objects.bulk_create(
        [Merchant(name=f"Dup {i % 7}", slug=f"dup-{i}", category=cat) for i in range(1000)]
    )
    seen, cursor = [], None
    while True:
        url = "/api/v1/merchants/?limit=200" + (f"&cursor={cursor}" if cursor else "")
        resp = auth_client.get(url)
        assert resp.status_code == 200
        body = resp.json()
        seen += [m["id"] for m in body["results"]]
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert len(seen) == Merchant.objects.count()
    assert len(set(seen)) == len(seen)


@pytest.mark.django_db
def test_bad_cursor_is_400(auth_client, catalog):
    assert auth_client.get("/api/v1/merchants/?cursor=not-base64!!").status_code == 400
    wrong_shape = base64.urlsafe_b64encode(b'"x"').decode()
    assert auth_client.get(f"/api/v1/merchants/?cursor={wrong_shape}").status_code == 400


@pytest.mark.django_db
def test_limit_is_capped_and_defaulted(auth_client, catalog):
    cat = Category.objects.get(slug="coffee")
    Merchant.objects.bulk_create(
        [Merchant(name=f"M {i}", slug=f"m-{i}", category=cat) for i in range(300)]
    )
    resp = auth_client.get("/api/v1/merchants/?limit=999")
    assert resp.status_code == 200 and len(resp.json()["results"]) == 200
    assert len(auth_client.get("/api/v1/merchants/").json()["results"]) == 50
    assert auth_client.get("/api/v1/merchants/?limit=abc").status_code == 400

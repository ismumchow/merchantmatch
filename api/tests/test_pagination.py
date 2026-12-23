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


def _cursor(payload: str) -> str:
    return base64.urlsafe_b64encode(payload.encode()).decode()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "path,token",
    [
        ("/api/v1/merchants/", "not-base64!!"),
        ("/api/v1/merchants/", _cursor('"x"')),  # not a list
        ("/api/v1/merchants/", _cursor('["a"]')),  # wrong length
        ("/api/v1/merchants/", _cursor('["a", "b"]')),  # id is not an integer
        ("/api/v1/merchants/", _cursor('[1, {"x": 1}]')),  # nested object
        ("/api/v1/merchants/", _cursor('["a\\u0000b", 1]')),  # NUL byte
        ("/api/v1/requests/", _cursor('["2024-01-01T00:00:00+00:00", "abc"]')),
        ("/api/v1/requests/", _cursor('["not a date", 1]')),
    ],
)
def test_bad_cursor_is_400_never_500(auth_client, catalog, path, token):
    resp = auth_client.get(f"{path}?cursor={token}")
    assert resp.status_code == 400, resp.content
    assert "cursor" in resp.json()


@pytest.mark.django_db
def test_search_with_nul_byte_is_not_a_500(auth_client, catalog):
    resp = auth_client.get("/api/v1/merchants/?q=blue%00bottle")
    assert resp.status_code in (200, 400)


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

import pytest
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_health_needs_no_key():
    assert APIClient().get("/api/v1/health/").status_code == 200


@pytest.mark.django_db
def test_missing_key_is_rejected(api_key):
    assert APIClient().get("/api/v1/whoami/").status_code in (401, 403)


@pytest.mark.django_db
def test_bad_key_is_401():
    c = APIClient()
    c.credentials(HTTP_X_API_KEY="nope")
    assert c.get("/api/v1/whoami/").status_code == 401


@pytest.mark.django_db
def test_inactive_key_is_401(api_key):
    key, plaintext = api_key
    key.is_active = False
    key.save()
    c = APIClient()
    c.credentials(HTTP_X_API_KEY=plaintext)
    assert c.get("/api/v1/whoami/").status_code == 401


@pytest.mark.django_db
def test_valid_key_identifies_itself(auth_client, api_key):
    key, _ = api_key
    resp = auth_client.get("/api/v1/whoami/")
    assert resp.status_code == 200
    assert resp.json() == {"key": key.prefix, "name": key.name}

import pytest
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_health_reports_ok(api_client):
    resp = api_client.get("/api/v1/health/")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "ok"}


@pytest.mark.django_db
def test_unknown_api_path_is_404_not_spa(auth_client):
    resp = auth_client.get("/api/v1/does-not-exist/")
    assert resp.status_code == 404


@pytest.mark.django_db
def test_non_api_path_serves_spa_when_built(settings, tmp_path):
    dist = tmp_path / "dashboard_dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><title>Merchant Match</title>")
    settings.DASHBOARD_DIST = dist
    resp = APIClient().get("/requests")
    assert resp.status_code == 200
    assert b"Merchant Match" in b"".join(resp.streaming_content)

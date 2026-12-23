import pytest


@pytest.mark.django_db
def test_health_reports_ok(api_client):
    resp = api_client.get("/api/v1/health/")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "ok"}

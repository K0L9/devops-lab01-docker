"""
Testy jednostkowe – bez prawdziwej bazy.
Funkcje z modułu `db` podmieniamy (monkeypatch), więc testujemy tylko logikę endpointów.
"""
import pytest

from app import create_app, db


@pytest.fixture
def client():
    app = create_app({"TESTING": True, "APP_ENV": "test"})
    return app.test_client()


def test_health_ok_when_db_connected(client, monkeypatch):
    monkeypatch.setattr(db, "check_connection", lambda: True)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json() == {
        "status": "ok", "database": "connected", "app_env": "test", "version": "1.0.0"
    }


def test_health_503_when_db_down(client, monkeypatch):
    monkeypatch.setattr(db, "check_connection", lambda: False)
    resp = client.get("/health")
    assert resp.status_code == 503
    assert resp.get_json()["database"] == "disconnected"


def test_create_note_requires_text(client):
    resp = client.post("/api/notes", json={})
    assert resp.status_code == 400


def test_metrics_endpoint(client):
    resp = client.get("/metrics")
    assert resp.status_code == 200
    assert b"app_requests_total" in resp.data

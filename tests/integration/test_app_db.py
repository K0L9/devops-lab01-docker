"""
Testy integracyjne – uruchamiane w kontenerze `tests`, w tej samej sieci co `app` i `db`.

Sprawdzają prawdziwą komunikację: test -> HTTP -> aplikacja -> PostgreSQL,
a potem zaglądają bezpośrednio do bazy, czy dane naprawdę tam trafiły.
"""
import os
import uuid

import psycopg
import pytest
import requests

from app import db

APP_URL = os.getenv("APP_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not APP_URL, reason="brak APP_URL – testy integracyjne tylko w kontenerze"),
]


def test_health_reports_database_connected():
    resp = requests.get(f"{APP_URL}/health", timeout=5)
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"
    assert body["app_env"] in {"development", "production"}


def test_database_reachable_from_test_container():
    with psycopg.connect(db.conninfo()) as conn:
        version = conn.execute("SELECT version()").fetchone()[0]
    assert "PostgreSQL" in version


def test_note_is_saved_in_database():
    text = f"test-integracyjny-{uuid.uuid4()}"

    # 1) zapis przez REST API
    resp = requests.post(f"{APP_URL}/api/notes", json={"text": text}, timeout=5)
    assert resp.status_code == 201
    note_id = resp.json()["id"]

    # 2) odczyt przez REST API
    notes = requests.get(f"{APP_URL}/api/notes", timeout=5).json()
    assert any(n["id"] == note_id and n["text"] == text for n in notes)

    # 3) weryfikacja bezpośrednio w bazie (z pominięciem aplikacji)
    with psycopg.connect(db.conninfo()) as conn:
        row = conn.execute("SELECT text FROM notes WHERE id = %s", (note_id,)).fetchone()
    assert row is not None and row[0] == text

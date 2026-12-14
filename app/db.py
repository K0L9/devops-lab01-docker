"""
Obsługa bazy PostgreSQL (biblioteka psycopg 3).

Parametry połączenia pochodzą ze zmiennych środowiskowych – te same nazwy,
których używa oficjalny obraz `postgres` (POSTGRES_DB, POSTGRES_USER, ...).
Dzięki temu cała konfiguracja jest w jednym pliku `.env`.
"""
import logging
import os
import time

import psycopg

log = logging.getLogger("app.db")


def conninfo() -> str:
    """Buduje napis połączenia z wartości w zmiennych środowiskowych."""
    return (
        f"host={os.getenv('DB_HOST', 'localhost')} "
        f"port={os.getenv('DB_PORT', '5432')} "
        f"dbname={os.getenv('POSTGRES_DB', 'app')} "
        f"user={os.getenv('POSTGRES_USER', 'app')} "
        f"password={os.getenv('POSTGRES_PASSWORD', '')} "
        f"connect_timeout=3"
    )


def get_connection() -> psycopg.Connection:
    return psycopg.connect(conninfo())


def check_connection() -> bool:
    """Zwraca True, jeśli baza odpowiada na `SELECT 1`."""
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1")
        return True
    except psycopg.Error as exc:
        log.warning("Brak połączenia z bazą: %s", exc)
        return False


def init_db(retries: int = 10, delay: float = 2.0) -> None:
    """Tworzy tabelę `notes`. Ponawia próby – baza może startować dłużej niż aplikacja."""
    for attempt in range(1, retries + 1):
        try:
            with get_connection() as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS notes (
                        id         SERIAL PRIMARY KEY,
                        text       TEXT NOT NULL,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                    )
                    """
                )
            log.info("Baza gotowa (tabela notes istnieje)")
            return
        except psycopg.Error as exc:
            log.warning("Próba %d/%d – baza niedostępna: %s", attempt, retries, exc)
            time.sleep(delay)
    log.error("Nie udało się połączyć z bazą – /health zwróci 503")


def add_note(text: str) -> dict:
    with get_connection() as conn:
        row = conn.execute(
            "INSERT INTO notes (text) VALUES (%s) RETURNING id, text, created_at",
            (text,),
        ).fetchone()
    return {"id": row[0], "text": row[1], "created_at": row[2].isoformat()}


def list_notes() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, text, created_at FROM notes ORDER BY id"
        ).fetchall()
    return [{"id": r[0], "text": r[1], "created_at": r[2].isoformat()} for r in rows]

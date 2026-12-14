"""Endpointy REST API."""
from flask import Blueprint, current_app, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest

from . import db

bp = Blueprint("api", __name__)

# Licznik żądań dla Prometheusa (endpoint /metrics).
REQUEST_COUNT = Counter(
    "app_requests_total", "Liczba żądań HTTP", ["method", "path", "status"]
)


@bp.get("/health")
def health():
    """Status systemu: czy aplikacja żyje i czy ma połączenie z bazą."""
    db_ok = db.check_connection()
    body = {
        "status": "ok" if db_ok else "degraded",
        "database": "connected" if db_ok else "disconnected",
        "app_env": current_app.config["APP_ENV"],
        "version": current_app.config["APP_VERSION"],
    }
    # 503 = usługa niedostępna -> healthcheck Dockera oznaczy kontener jako "unhealthy"
    return jsonify(body), (200 if db_ok else 503)


@bp.get("/api/notes")
def get_notes():
    return jsonify(db.list_notes())


@bp.post("/api/notes")
def create_note():
    data = request.get_json(silent=True) or {}
    text = str(data.get("text", "")).strip()
    if not text:
        return jsonify({"error": "pole 'text' jest wymagane"}), 400
    return jsonify(db.add_note(text)), 201


@bp.get("/metrics")
def metrics():
    """Metryki w formacie Prometheusa (koncepcja monitoringu – patrz README)."""
    return generate_latest(), 200, {"Content-Type": CONTENT_TYPE_LATEST}

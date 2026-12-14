"""
Prosta aplikacja Flask (REST API) – wspólna aplikacja dla laboratoriów DevOps.

Fabryka aplikacji `create_app()` tworzy obiekt Flask, konfiguruje logowanie,
rejestruje endpointy i (poza trybem testów jednostkowych) zakłada tabelę w bazie.
"""
import logging
import os
import time

from flask import Flask, g, request

from . import db
from .routes import bp, REQUEST_COUNT


def configure_logging(app_env: str) -> None:
    """Logi idą na stdout – Docker zbiera je i pokazuje w `docker logs`."""
    level = logging.DEBUG if app_env == "development" else logging.INFO
    logging.basicConfig(
        level=level,
        format=f"%(asctime)s %(levelname)s [{app_env}] %(name)s: %(message)s",
        force=True,
    )


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config["APP_ENV"] = os.getenv("APP_ENV", "development")
    app.config["APP_VERSION"] = os.getenv("APP_VERSION", "1.0.0")
    app.config["TESTING"] = False
    if config:
        app.config.update(config)

    configure_logging(app.config["APP_ENV"])
    log = logging.getLogger("app")

    app.register_blueprint(bp)

    # --- prosty log każdego żądania (metoda, ścieżka, kod, czas) ---
    @app.before_request
    def _start_timer():
        g.start = time.perf_counter()

    @app.after_request
    def _log_request(response):
        ms = (time.perf_counter() - g.get("start", time.perf_counter())) * 1000
        REQUEST_COUNT.labels(request.method, request.path, response.status_code).inc()
        if request.path != "/metrics":
            log.info("%s %s -> %s (%.1f ms)", request.method, request.path,
                     response.status_code, ms)
        return response

    # W testach jednostkowych nie łączymy się z bazą.
    if not app.config["TESTING"]:
        db.init_db()

    log.info("Aplikacja uruchomiona: APP_ENV=%s, wersja=%s",
             app.config["APP_ENV"], app.config["APP_VERSION"])
    return app

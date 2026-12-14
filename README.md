# Lab 1 – Środowisko wytwarzania aplikacji webowej w Dockerze

Aplikacja **Python 3.12 + Flask** (REST API) z bazą **PostgreSQL 16**, uruchamiana w kontenerach
w dwóch środowiskach: **dev** i **prod**, z kontenerem testów integracyjnych (**pytest**).

Autor: Mykola Koval (22887) – przedmiot DevOps.

## Struktura

```
app/                      kod aplikacji (Flask)
  __init__.py             create_app(): konfiguracja, logowanie, rejestracja endpointów
  db.py                   połączenie z PostgreSQL (psycopg 3), tabela notes
  routes.py               endpointy: /health, /api/notes, /metrics
tests/unit/               testy jednostkowe (bez bazy – monkeypatch)
tests/integration/        testy integracyjne: test -> HTTP -> app -> PostgreSQL
Dockerfile                multi-stage: builder, builder-dev, base, dev, test, prod
docker-compose.yml        konfiguracja bazowa: app + db + adminer + tests
docker-compose.dev.yml    nakładka dev: hot reload, debugger, port bazy
docker-compose.prod.yml   nakładka prod: gunicorn, restart, limity, read-only
.env.example              wzór konfiguracji (prawdziwy .env NIE jest w repo)
docs/Dockerfile.single-stage  obraz jednoetapowy – tylko do porównania rozmiaru
```

## Endpointy

| Metoda | Ścieżka      | Opis |
|--------|--------------|------|
| GET    | `/health`    | status systemu: `status`, `database` (connected/disconnected), `app_env`, `version`; 200 lub 503 |
| GET    | `/api/notes` | lista notatek z bazy |
| POST   | `/api/notes` | dodanie notatki, body: `{"text": "..."}` |
| GET    | `/metrics`   | metryki w formacie Prometheusa |

## Konfiguracja (.env)

```powershell
copy .env.example .env      # potem ustaw własne hasło w .env
```

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | dane bazy (używane przez `db` i `app`) | – (wymagane) |
| `APP_PORT` | port aplikacji na hoście | 5000 |
| `DB_HOST_PORT` | port bazy na hoście (tylko dev) | 5432 |
| `ADMINER_PORT` | port Adminera | 8080 |
| `APP_VERSION` | wersja (tag obrazu, pole w /health) | 1.0.0 |

Compose automatycznie czyta `.env` z katalogu projektu. Brak wymaganej zmiennej kończy się
czytelnym błędem (`${POSTGRES_DB:?ustaw POSTGRES_DB w .env}`). Każdą wartość można też nadpisać
w powłoce, np. `$env:APP_PORT=8000; docker compose ... up -d`.

## Środowisko developerskie

```powershell
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
```

- aplikacja: http://localhost:5000/health (Flask `--debug`: debugger + **hot reload**,
  katalog `app/` zamontowany z hosta – zapis pliku powoduje restart aplikacji),
- Adminer: http://localhost:8080 (serwer `db`, dane z `.env`),
- PostgreSQL dostępny z hosta na `localhost:5432`.

## Środowisko produkcyjne

```powershell
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

- obraz z etapu `prod`: gunicorn (2 workery), bez debuggera i bez pytest, użytkownik `appuser` (nie root),
- `restart: unless-stopped`, limity CPU/RAM, `read_only: true` + `tmpfs /tmp`,
- baza niedostępna z hosta, dane w trwałym wolumenie `lab01_pgdata_prod`,
- Adminer wyłączony (włączenie awaryjne: `--profile tools`).

> Dev i prod to osobne projekty Compose (`lab01-dev`, `lab01-prod`) z osobnymi wolumenami.
> Oba publikują port 5000 – uruchamiaj jedno naraz (albo zmień `APP_PORT`).

## Testy

```powershell
# testy jednostkowe + integracyjne w kontenerze (środowisko musi działać – np. dev)
docker compose -f docker-compose.yml -f docker-compose.dev.yml --profile test run --rm -T tests
```

Kontener `tests` (etap `test` Dockerfile) jest w tej samej sieci `backend`, więc łączy się
z aplikacją (`http://app:5000`) i bazą (`db:5432`) po nazwach usług. Testy integracyjne:

1. `/health` zwraca `database: connected`,
2. bezpośrednie połączenie z PostgreSQL z kontenera testów,
3. `POST /api/notes` → `GET /api/notes` → sprawdzenie wiersza bezpośrednio w tabeli `notes`.

Raport JUnit trafia do `reports/junit.xml` (przyda się w CI/CD).

## Najważniejsze komendy

```powershell
docker compose -f docker-compose.yml -f docker-compose.dev.yml ps        # stan usług
docker compose -f docker-compose.yml -f docker-compose.dev.yml logs -f app   # logi na żywo
docker compose -f docker-compose.yml -f docker-compose.dev.yml exec db psql -U appuser -d appdb
docker compose -f docker-compose.yml -f docker-compose.dev.yml down      # stop (dane zostają)
docker compose -f docker-compose.yml -f docker-compose.dev.yml down -v   # stop + usunięcie wolumenu
docker compose -f docker-compose.yml -f docker-compose.prod.yml config   # podgląd scalonej konfiguracji
docker logs lab01-prod-app-1 --since 10m     # logi pojedynczego kontenera
docker images lab01-app                      # rozmiary obrazów
docker stats --no-stream                     # zużycie CPU/RAM
```

## Logi i monitoring

**Teraz (zrealizowane):** aplikacja loguje na stdout (`czas poziom [APP_ENV] moduł: komunikat`,
każde żądanie z kodem i czasem). Docker zbiera logi sterownikiem `json-file` z rotacją
(`max-size: 10m`, `max-file: 3`). Podgląd: `docker logs`, `docker compose logs -f`.
Healthchecki (`pg_isready`, `/health`) pokazują stan w `docker compose ps`.
Endpoint `/metrics` wystawia licznik `app_requests_total` w formacie Prometheusa.

**Koncepcja rozbudowy:**

```
                 ┌────────────┐  scrape /metrics   ┌────────────┐      ┌─────────┐
  app (Flask) ───┤ Prometheus ├───────────────────►│ Alertmanager│      │ Grafana │
  postgres ──────┤  (+ postgres_exporter, cAdvisor)│  e-mail/Slack│◄─────┤dashboardy│
                 └────────────┘                    └────────────┘      └─────────┘

  stdout kontenerów → /var/lib/docker/containers/*/*-json.log
        → Filebeat (autodiscover Dockera) → Logstash (parsowanie, pola APP_ENV, status)
        → Elasticsearch (indeks lab01-logs-*) → Kibana (wyszukiwanie, wykresy błędów 5xx)
```

- **Prometheus**: kolejne usługi w `docker-compose.monitoring.yml` (prometheus, grafana,
  cadvisor – metryki kontenerów, postgres_exporter – metryki bazy); `prometheus.yml` z celem
  `app:5000/metrics`; alerty np. `up == 0` albo wzrost odpowiedzi 5xx.
- **ELK**: Filebeat jako kontener z zamontowanym `/var/lib/docker/containers` (tylko odczyt)
  wysyła logi do Logstash/Elasticsearch; alternatywnie sterownik `gelf` w `logging:`.
  W Kibanie filtrowanie po `container.name`, `APP_ENV`, kodzie odpowiedzi.

## Multi-stage – porównanie rozmiaru

| Obraz | Rozmiar |
|---|---|
| `lab01-app:single-stage` (python:3.12, wszystko w jednym etapie) | 1,69 GB |
| `lab01-app:dev` (slim + zależności testowe) | 233 MB |
| `lab01-app:1.0.0` (prod, multi-stage) | 224 MB |

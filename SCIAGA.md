# Ściąga na obronę – Lab 1 (Docker, Docker Compose)

## Co zrobiliśmy (w 30 sekund)
Aplikacja Flask (`/health`, `/api/notes`, `/metrics`) + PostgreSQL + Adminer w Docker Compose.
Jeden wieloetapowy Dockerfile (etapy: builder → dev / test / prod). Plik bazowy `docker-compose.yml`
oraz nakładki `docker-compose.dev.yml` (hot reload, debugger, port bazy) i `docker-compose.prod.yml`
(gunicorn, restart, limity, read-only, bez Adminera). Hasła w `.env` (poza gitem). Kontener `tests` z pytest:
4 testy jednostkowe + 3 integracyjne aplikacja ↔ baza. Logi przez `json-file` z rotacją, a koncepcja Prometheus/ELK jest w README.

## Dlaczego tak
- **Multi-stage** – w obrazie produkcyjnym jest tylko kod i gotowy venv, bez kompilatorów, pip cache i pytest.
  Wynik: 224 MB zamiast 1,69 GB. Mniej rzeczy w obrazie to też mniejsza powierzchnia ataku.
- **`COPY requirements.txt` przed `COPY app`** – cache warstw: zmiana kodu nie reinstaluje pakietów.
- **venv w `/opt/venv`** – łatwo skopiować jednym `COPY --from=builder` do czystego obrazu.
- **Użytkownik `appuser`** – kontener nie działa jako root.
- **Plik bazowy + nakładki** – wspólna część raz, różnice dev/prod jawne i krótkie.
- **Osobne nazwy projektów** (`lab01-dev`, `lab01-prod`) – osobne kontenery, sieci i wolumeny.
- **Healthchecki + `depends_on: condition: service_healthy`** – app startuje po bazie, testy po app.
- **`${VAR:?komunikat}`** – brak hasła w `.env` kończy się błędem zamiast cichym startem bez hasła.
- **Hot reload na Windows** – inotify nie przechodzi przez montowanie z Windows, a reloader `stat` (polling) działa.

## Najważniejsze komendy
```powershell
copy .env.example .env
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.dev.yml ps
docker compose -f docker-compose.yml -f docker-compose.dev.yml logs -f app
docker compose -f docker-compose.yml -f docker-compose.dev.yml --profile test run --rm -T tests
docker compose -f docker-compose.yml -f docker-compose.dev.yml down        # dane zostają
docker compose -f docker-compose.yml -f docker-compose.dev.yml down -v     # usuwa też wolumen
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.prod.yml config     # scalona konfiguracja
docker images lab01-app ; docker volume ls ; docker logs <kontener>
docker compose ... exec db psql -U appuser -d appdb
```

## Pytania, które może zadać prowadzący

1. **Co daje multi-stage build i jak to u Ciebie wygląda?**
   Kilka `FROM` w jednym pliku. Wcześniejsze etapy budują (instalacja pakietów do `/opt/venv`), a końcowy
   kopiuje tylko wynik (`COPY --from=builder`). Etap wybieram `target:` w Compose: dev, test albo prod.
   Prod ma 224 MB wobec 1,69 GB obrazu jednoetapowego i nie zawiera pytest ani narzędzi budowania.

2. **Czym różni się środowisko dev od prod?**
   Dev: Flask `--debug` (debugger + hot reload), kod montowany z hosta, baza wystawiona na port 5432, Adminer.
   Prod: gunicorn z 2 workerami, kod w obrazie, `restart: unless-stopped`, limity CPU/RAM, `read_only` + `tmpfs /tmp`,
   użytkownik bez roota, baza niewystawiona na hosta, Adminer wyłączony profilem, osobny trwały wolumen.

3. **Jak kontenery się widzą i jak aplikacja znajduje bazę?**
   Wszystkie są w sieci `backend` (bridge zdefiniowany przez użytkownika), więc wbudowany DNS Dockera rozwiązuje
   nazwy usług. Aplikacja łączy się z hostem `db`, a testy z `http://app:5000`. Na hosta publikuję tylko potrzebne porty.

4. **Co się stanie z danymi po `docker compose down`? A po `down -v`?**
   `down` usuwa kontenery i sieć, ale nazwany wolumen zostaje, więc po `up` dane w bazie są (pokazane na zrzucie 11).
   `down -v` usuwa też wolumeny, czyli dane znikają.

5. **Jak działają testy integracyjne i dlaczego w kontenerze?**
   Kontener `tests` (etap `test`, profil `test`) działa w tej samej sieci i startuje dopiero, gdy app jest healthy.
   Test robi `POST /api/notes`, potem `GET`, a na koniec łączy się bezpośrednio z PostgreSQL i sprawdza wiersz w tabeli.
   W kontenerze, bo wtedy środowisko testów jest identyczne lokalnie i w CI. Wystarczy Docker, wynik idzie do `reports/junit.xml`.

**Dodatkowo, gdyby padło:**
- *Gdzie są hasła?* W `.env`, który jest w `.gitignore`. W repo jest tylko `.env.example`, a Compose czyta `.env` automatycznie.
- *Jak monitorować?* Teraz: `docker logs` / `compose logs`, healthchecki, `/metrics`. Koncepcja: Prometheus
  zbiera `/metrics` (+ cAdvisor, postgres_exporter), Grafana pokazuje dashboardy, Alertmanager wysyła alerty.
  Logi: Filebeat czyta pliki json-file z `/var/lib/docker/containers` i wysyła je do Logstash, a dalej do Elasticsearch i Kibany.

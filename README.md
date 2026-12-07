# Asystent Rekrutacji i Analizy CV

Aplikacja stoi w Docker Compose, w osobnej sieci `hr_assistant_net`. Sześć usług to frontend, backend, worker Celery, PostgreSQL, Redis i Ollama. Agenty parsowania i oceny nie mają własnych kontenerów: ich kod uruchamia się w backendzie i w workerze, a model wołają pod adresem `http://ollama:11434`.

Porty na hoście są związane z `127.0.0.1`. Ollama nie ma portu na hoście, widać ją tylko wewnątrz sieci.

## Usługi

| Usługa | Adres na hoście | Rola |
| --- | --- | --- |
| frontend | http://127.0.0.1:8080 | Placeholder SPA (nginx) |
| backend | http://127.0.0.1:8000 | API, zdrowie i upload CV |
| worker | - | Celery, kolejka `cv`, limit `LLM_MAX_CONCURRENCY` |
| postgres | 127.0.0.1:5432 | Baza PostgreSQL 16 |
| redis | 127.0.0.1:6379 | Broker, wyniki zadań, cache GitHuba |
| ollama | tylko sieć Dockera | Lokalny model, wolumen `ollama_data` |

Worker dostaje `DATABASE_URL` i `REDIS_CACHE_URL`, bo w tym kontenerze ruszy graf agentów. Sterownik bazy uzgodniony z Osobą 1 to `psycopg[binary]` (psycopg 3), nie `psycopg2`.

## Redis

| Baza | Zmienna | Zawartość |
| --- | --- | --- |
| 0 | `CELERY_BROKER_URL` | Kolejka zadań CV |
| 1 | `CELERY_RESULT_BACKEND`, `REDIS_PROGRESS_URL` | Wyniki Celery, żywy postęp `cv:progress:{file_id}` (TTL 24 h), licznik `llm:active` (TTL ze zmiennej `LLM_SLOT_TTL_SECONDS`, domyślnie 1200 s) |
| 2 | `REDIS_CACHE_URL` | Cache odpowiedzi GitHub API |

Klucze cache, z których korzysta klient GitHuba:

| Klucz | TTL |
| --- | --- |
| `github:user:{login}:profile` | 3600 s |
| `github:user:{login}:repos` | 1800 s |

Pliki CV leżą na wolumenie `uploads` (`files/{id}`). Trwały status (`PENDING`, `PROCESSING`, `DONE`, `FAILED`) jest w adapterze JSON `index/{id}.json` do czasu tabeli Osoby 1. Redis trzyma tylko bieżący procent. Po wygaśnięciu klucza API oddaje status z repozytorium, a nie z powrotem `queued`.

## Pliki CV

Każdy endpoint pod `/uploads` wymaga nagłówka `Authorization: Bearer <token>`. Do czasu auth Osoby 1 sprawdzana jest tylko obecność tokenu.

`POST /uploads` przyjmuje pole `offer_id` i do 20 plików PDF/DOCX (do 10 MB). Odpowiedź dzieli pliki na `accepted` i `rejected`. Gdy nic nie przeszło, status to 400. Gdy padnie sama kolejka, plik znika z dysku i status to 503.

| Metoda | Ścieżka | Efekt |
| --- | --- | --- |
| POST | `/uploads` | Zapis i wrzucenie do kolejki |
| GET | `/uploads?offer_id=` | Lista CV oferty ze statusem |
| GET | `/uploads/progress?offer_id=` | Liczniki pending/processing/done/failed |
| GET | `/uploads/{id}/preview` | Oryginał inline |
| GET | `/uploads/{id}` | Oryginał jako pobranie |
| GET | `/uploads/{id}/progress` | Status, krok, procent i `error` |

Postęp ma pola `status`, `step`, `progress` i `error`. Kroki to `queued`, `stored`, `waiting_for_model`, `analyzing`, `done`, `failed`. Brak Ollamy albo modelu kończy się `FAILED`, bez procentu 100.

`run_analysis_pipeline` w `backend/app/worker/tasks.py` jest miejscem na graf LangGraph Osoby 4.

## Uruchomienie

```powershell
copy .env.example .env
docker compose up --build
```

Przy pracy nad kodem Pythona, bez przebudowy obrazu:

```powershell
docker compose -f docker-compose.yml -f docker-compose.dev.yml up
```

Pobranie modelu jest świadomie poza zwykłym `up` (profil `models`, jeden raz przy instalacji). `docker compose up` go nie ściąga.

```powershell
docker compose --profile models up ollama-pull
```

Sprawdzenie:

```powershell
curl http://127.0.0.1:8000/health
```

`ollama` w odpowiedzi ma być `reachable`, gdy usługa wstanie. Sam model pojawia się po `ollama-pull`.

Zatrzymanie:

```powershell
docker compose down
```

# Asystent Rekrutacji i Analizy CV

Aplikacja stoi w Docker Compose, w osobnej sieci `hr_assistant_net`. Sześć usług to frontend, backend, worker Celery, PostgreSQL, Redis i Ollama. Agenty parsowania i oceny nie mają własnych kontenerów: ich kod uruchamia się w backendzie i w workerze, a model wołają pod adresem `http://ollama:11434`.

Porty na hoście są związane z `127.0.0.1`. Ollama nie ma portu na hoście, widać ją tylko wewnątrz sieci.

## Usługi

| Usługa | Adres na hoście | Rola |
| --- | --- | --- |
| frontend | http://127.0.0.1:8080 | Placeholder SPA (nginx) |
| backend | http://127.0.0.1:8000 | API, zdrowie i upload CV |
| worker | — | Celery, kolejka `cv`, jedno zadanie naraz |
| postgres | 127.0.0.1:5432 | Baza PostgreSQL 16 |
| redis | 127.0.0.1:6379 | Broker, wyniki zadań, cache GitHuba |
| ollama | tylko sieć Dockera | Lokalny model, wolumen `ollama_data` |

## Redis

| Baza | Zmienna | Zawartość |
| --- | --- | --- |
| 0 | `CELERY_BROKER_URL` | Kolejka zadań CV |
| 1 | `CELERY_RESULT_BACKEND`, `REDIS_PROGRESS_URL` | Wyniki Celery, postęp `cv:progress:{file_id}` (TTL 24 h), licznik `llm:active` |
| 2 | `REDIS_CACHE_URL` | Cache odpowiedzi GitHub API |

Klucze cache, z których korzysta klient GitHuba:

| Klucz | TTL |
| --- | --- |
| `github:user:{login}:profile` | 3600 s |
| `github:user:{login}:repos` | 1800 s |

CV i raporty nie leżą w Redisie. Pliki są na wolumenie `uploads`.

## Pliki CV

`POST /uploads` przyjmuje pole `offer_id` i wiele plików PDF/DOCX (do 20, do 10 MB). Oryginał dostaje losowe id. Na dysku treść jest w `files/{id}`, metadane w `index/{id}.json`. Nazwa z requestu nie jest ścieżką zapisu.

| Metoda | Ścieżka | Efekt |
| --- | --- | --- |
| POST | `/uploads` | Zapis i wrzucenie do kolejki |
| GET | `/uploads?offer_id=` | Lista CV oferty |
| GET | `/uploads/{id}/preview` | Oryginał inline |
| GET | `/uploads/{id}` | Oryginał jako pobranie |
| GET | `/uploads/{id}/progress` | Procent i krok zadania |

Worker bierze plik, czeka na wolny slot modelu (`LLM_MAX_CONCURRENCY`, domyślnie 1, zbieżne z `--concurrency=1`) i ustawia krok `ready_for_parsing`. Treści CV ten worker nie analizuje.

## Uruchomienie

```powershell
copy .env.example .env
docker compose up --build
```

Pierwsze pobranie modelu (osobny, jednorazowy przebieg, nie siódma usługa aplikacji):

```powershell
docker compose --profile models up ollama-pull
```

Sprawdzenie:

```powershell
curl http://127.0.0.1:8000/health
```

`ollama` w odpowiedzi ma być `reachable`, gdy modelowa usługa wstanie. Sam model pojawia się po `ollama-pull`.

Zatrzymanie:

```powershell
docker compose down
```

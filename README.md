# Asystent Rekrutacji i Analizy CV

Aplikacja działa w Docker Compose. Model językowy zostaje w **lokalnej Ollamie** na komputerze i nie jest kontenerem.

## Usługi

| Usługa | Adres na hoście | Rola |
| --- | --- | --- |
| frontend | http://localhost:8080 | Placeholder SPA (nginx) |
| backend | http://localhost:8000 | API, `GET /health` |
| worker | — | Worker Celery, kolejka `cv` |
| postgres | localhost:5432 | Baza PostgreSQL 16 |
| redis | localhost:6379 | Broker Celery (db 0) i wyniki zadań (db 1) |

Redis nie trzyma CV ani raportów. Rozdziela pracę workera od API, żeby wgrywanie i analiza szły w tle, bez blokowania requestów.

## Ollama na hoście

Ollama domyślnie słucha tylko na `127.0.0.1`. Kontener jej wtedy nie zobaczy. Przed startem stosu ustaw nasłuch i pobierz model (Windows, nowe okno terminala po `setx`):

```powershell
setx OLLAMA_HOST "0.0.0.0:11434"
ollama pull qwen2.5:7b
```

Kontenery wchodzą na hosta przez `http://host.docker.internal:11434`. Nazwa modelu jest w `OLLAMA_MODEL` (domyślnie `qwen2.5:7b`).

## Uruchomienie

```powershell
copy .env.example .env
docker compose up --build
```

Sprawdzenie, że API widzi lokalną Ollamę:

```powershell
curl http://localhost:8000/health
```

`ollama` w odpowiedzi ma być `reachable`. Z workera to samo robi zadanie `worker.check_ollama`.

Zatrzymanie:

```powershell
docker compose down
```

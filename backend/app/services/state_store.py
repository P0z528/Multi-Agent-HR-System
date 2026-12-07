"""Bieżący postęp CV w Redisie i atomowy limit wejść na lokalny model."""

from __future__ import annotations

import json
import os

import redis

PROGRESS_PREFIX = "cv:progress:"
SLOT_KEY = "llm:active"
PROGRESS_TTL_SECONDS = 24 * 60 * 60
DEFAULT_SLOT_TTL_SECONDS = 20 * 60

_ACQUIRE_SLOT = """
local current = redis.call('INCR', KEYS[1])
redis.call('EXPIRE', KEYS[1], tonumber(ARGV[1]))
if current > tonumber(ARGV[2]) then
  redis.call('DECR', KEYS[1])
  return 0
end
return 1
"""

_client: redis.Redis | None = None
_client_url: str | None = None


def client() -> redis.Redis:
    """Jedna pula połączeń do bazy 1. Testy podmieniają tę funkcję."""
    global _client, _client_url
    url = os.getenv("REDIS_PROGRESS_URL", "redis://redis:6379/1")
    if _client is None or _client_url != url:
        _client = redis.Redis.from_url(url, decode_responses=True)
        _client_url = url
    return _client


def write_progress(
    file_id: str,
    *,
    offer_id: str,
    status: str,
    step: str,
    progress: int,
    error: str | None,
) -> None:
    """Zapisuje żywy postęp pod kluczem cv:progress:{file_id}. To nie jest trwaly status."""
    payload = {
        "file_id": file_id,
        "offer_id": offer_id,
        "status": status,
        "step": step,
        "progress": progress,
        "error": error,
    }
    client().set(f"{PROGRESS_PREFIX}{file_id}", json.dumps(payload), ex=PROGRESS_TTL_SECONDS)


def read_progress(file_id: str) -> dict | None:
    """Odczytuje żywy postęp. None oznacza, że klucz wygasł albo worker jeszcze nie pisał."""
    raw = client().get(f"{PROGRESS_PREFIX}{file_id}")
    if raw is None:
        return None
    return json.loads(raw)


def slot_ttl_seconds() -> int:
    """Czas życia semafora. Domyślnie 20 minut, bo analiza na CPU bywa dłuższa niż 5."""
    return int(os.getenv("LLM_SLOT_TTL_SECONDS", str(DEFAULT_SLOT_TTL_SECONDS)))


def acquire_slot(limit: int | None = None) -> bool:
    """Atomowo zajmuje slot modelu. Fałsz oznacza, że limit LLM_MAX_CONCURRENCY jest pełny."""
    slots = limit if limit is not None else int(os.getenv("LLM_MAX_CONCURRENCY", "1"))
    acquired = client().eval(_ACQUIRE_SLOT, 1, SLOT_KEY, slot_ttl_seconds(), slots)
    return int(acquired) == 1


def release_slot() -> None:
    """Oddaje slot modelu po zakończeniu albo błędzie zadania."""
    connection = client()
    if int(connection.decr(SLOT_KEY)) < 0:
        connection.set(SLOT_KEY, 0, ex=slot_ttl_seconds())

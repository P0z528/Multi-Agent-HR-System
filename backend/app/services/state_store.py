"""Postęp przetwarzania CV i limit równoległych wejść na lokalny model."""

from __future__ import annotations

import json
import os

import redis

PROGRESS_PREFIX = "cv:progress:"
SLOT_KEY = "llm:active"
PROGRESS_TTL_SECONDS = 24 * 60 * 60
SLOT_TTL_SECONDS = 5 * 60


def client() -> redis.Redis:
    """Połączenie do bazy 1: postęp zadań i licznik obciążenia modelu."""
    url = os.getenv("REDIS_PROGRESS_URL", "redis://redis:6379/1")
    return redis.Redis.from_url(url, decode_responses=True)


def write_progress(file_id: str, progress: int, step: str, **extra: str) -> None:
    """Zapisuje procent i nazwę kroku pod kluczem cv:progress:{file_id}."""
    payload = {"file_id": file_id, "progress": progress, "step": step, **extra}
    client().set(f"{PROGRESS_PREFIX}{file_id}", json.dumps(payload), ex=PROGRESS_TTL_SECONDS)


def read_progress(file_id: str) -> dict | None:
    """Odczytuje ostatni postęp CV. None oznacza, że worker jeszcze go nie zapisał."""
    raw = client().get(f"{PROGRESS_PREFIX}{file_id}")
    if raw is None:
        return None
    return json.loads(raw)


def acquire_slot(limit: int | None = None) -> bool:
    """Zajmuje jeden slot modelu. Fałsz oznacza, że limit LLM_MAX_CONCURRENCY jest wyczerpany."""
    slots = limit if limit is not None else int(os.getenv("LLM_MAX_CONCURRENCY", "1"))
    connection = client()
    current = connection.incr(SLOT_KEY)
    connection.expire(SLOT_KEY, SLOT_TTL_SECONDS)
    if int(current) > slots:
        connection.decr(SLOT_KEY)
        return False
    return True


def release_slot() -> None:
    """Oddaje slot modelu po zakończeniu albo błędzie zadania."""
    connection = client()
    if int(connection.decr(SLOT_KEY)) < 0:
        connection.set(SLOT_KEY, 0, ex=SLOT_TTL_SECONDS)

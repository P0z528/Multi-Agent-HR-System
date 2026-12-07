"""Zadania w tle: ping workera, sprawdzenie Ollamy i przyjęcie CV na slot modelu."""

import os

import httpx

from app.services import state_store, storage
from app.worker.celery_app import celery_app


def ollama_base_url() -> str:
    """Adres Ollamy w sieci Dockera. Domyślnie usługa ollama:11434."""
    return os.getenv("OLLAMA_BASE_URL", "http://ollama:11434").rstrip("/")


def ollama_model() -> str:
    """Nazwa modelu brana wyłącznie ze zmiennej OLLAMA_MODEL."""
    return os.getenv("OLLAMA_MODEL", "qwen2.5:7b")


@celery_app.task(name="worker.ping")
def ping() -> str:
    """Sprawdza, że worker żyje i odbiera kolejkę."""
    return "pong"


@celery_app.task(name="worker.check_ollama")
def check_ollama() -> dict:
    """Pyta Ollamę o listę modeli i mówi, czy skonfigurowany model jest pobrany."""
    return _model_status()


@celery_app.task(bind=True, name="worker.process_cv", max_retries=30)
def process_cv(self, file_id: str) -> dict:
    """Potwierdza zapis CV, czeka na wolny slot modelu i zostawia plik do agenta parsującego.

    Zadanie nie czyta treści CV. Ekstrakcja i ocena należą do kolejnych agentów.
    """
    record = storage.get_cv(file_id)
    state_store.write_progress(file_id, 20, "stored", offer_id=record.offer_id)
    if not state_store.acquire_slot():
        state_store.write_progress(file_id, 40, "waiting_for_model", offer_id=record.offer_id)
        raise self.retry(countdown=5)
    try:
        state_store.write_progress(file_id, 70, "checking_model", offer_id=record.offer_id)
        status = _model_status()
        step = "ready_for_parsing" if status["reachable"] else "model_unreachable"
        state_store.write_progress(
            file_id,
            100,
            step,
            offer_id=record.offer_id,
            model=status["model"],
        )
        return {"file_id": file_id, "offer_id": record.offer_id, "step": step, **status}
    finally:
        state_store.release_slot()


def _model_status() -> dict:
    model = ollama_model()
    try:
        response = httpx.get(f"{ollama_base_url()}/api/tags", timeout=3.0)
        response.raise_for_status()
        names = [item.get("name") for item in response.json().get("models", [])]
    except httpx.HTTPError as exc:
        return {"reachable": False, "model": model, "error": str(exc)}
    return {
        "reachable": True,
        "model": model,
        "model_present": model in names,
        "models": names,
    }

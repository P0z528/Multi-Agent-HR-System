"""Zadania w tle: ping workera, sprawdzenie Ollamy i przyjęcie CV na slot modelu."""

import logging
from pathlib import Path

import httpx
from celery.exceptions import MaxRetriesExceededError, Retry

from app.config import ollama_base_url, ollama_model
from app.services import state_store, storage
from app.services.cv_repository import RepositoryError, get_repository
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)


def run_analysis_pipeline(file_id: str, file_path: Path, offer_id: str) -> dict:
    """Punkt wpięcia grafu LangGraph Osoby 4. Na razie nie czyta treści CV."""
    return {"file_id": file_id, "offer_id": offer_id, "file_path": str(file_path)}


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
    """Prowadzi CV przez slot modelu i zostawia plik do agenta parsującego.

    Błąd Ollamy, brak modelu i wyjątek pipeline'u kończą się statusem FAILED.
    `self.retry` nie jest traktowany jak awaria analizy.
    """
    try:
        record = get_repository().get(file_id)
    except RepositoryError as exc:
        logger.exception("Brak metadanych CV %s", file_id)
        return _failed(file_id, "", str(exc), progress=0)

    _remember(record.file_id, record.offer_id, "PROCESSING", "stored", 20, None)
    acquired = False
    try:
        if not state_store.acquire_slot():
            _remember(record.file_id, record.offer_id, "PROCESSING", "waiting_for_model", 40, None)
            raise self.retry(countdown=5)
        acquired = True
        _remember(record.file_id, record.offer_id, "PROCESSING", "analyzing", 70, None)
        status = _model_status()
        if not status["reachable"]:
            message = status.get("error") or "Ollama nie odpowiada."
            return _failed(record.file_id, record.offer_id, message, progress=70)
        if not status["model_present"]:
            message = f"Brak modelu {status['model']} w Ollamie."
            return _failed(record.file_id, record.offer_id, message, progress=70)
        run_analysis_pipeline(record.file_id, storage.cv_path(record.file_id), record.offer_id)
        _remember(record.file_id, record.offer_id, "DONE", "done", 100, None)
        return {
            "file_id": record.file_id,
            "offer_id": record.offer_id,
            "status": "DONE",
            "step": "done",
            "progress": 100,
            "error": None,
        }
    except Retry:
        raise
    except MaxRetriesExceededError:
        logger.exception("CV %s nie dostało slotu modelu", file_id)
        return _failed(
            record.file_id,
            record.offer_id,
            "Przekroczono liczbę oczekiwań na wolny slot modelu.",
            progress=40,
        )
    except Exception as exc:
        logger.exception("Analiza CV %s nie doszła do końca", file_id)
        return _failed(record.file_id, record.offer_id, str(exc), progress=70)
    finally:
        if acquired:
            state_store.release_slot()


def _model_status() -> dict:
    model = ollama_model()
    try:
        response = httpx.get(f"{ollama_base_url()}/api/tags", timeout=3.0)
        response.raise_for_status()
        names = [item.get("name") for item in response.json().get("models", [])]
    except httpx.HTTPError as exc:
        return {"reachable": False, "model": model, "model_present": False, "error": str(exc)}
    present = _model_present(model, names)
    return {"reachable": True, "model": model, "model_present": present, "models": names}


def _model_present(model: str, names: list) -> bool:
    clean = [name for name in names if isinstance(name, str)]
    if model in clean:
        return True
    return ":" not in model and f"{model}:latest" in clean


def _remember(
    file_id: str,
    offer_id: str,
    status: str,
    step: str,
    progress: int,
    error: str | None,
) -> None:
    try:
        get_repository().update_status(file_id, status, error)
    except RepositoryError:
        logger.exception("Nie zapisano trwałego statusu CV %s", file_id)
    state_store.write_progress(
        file_id,
        offer_id=offer_id,
        status=status,
        step=step,
        progress=progress,
        error=error,
    )


def _failed(file_id: str, offer_id: str, error: str, progress: int) -> dict:
    if offer_id:
        _remember(file_id, offer_id, "FAILED", "failed", progress, error)
    return {
        "file_id": file_id,
        "offer_id": offer_id,
        "status": "FAILED",
        "step": "failed",
        "progress": progress,
        "error": error,
    }

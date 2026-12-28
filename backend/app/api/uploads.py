"""Masowy upload CV, podgląd oryginału i odczyt postępu kolejki."""

from __future__ import annotations

from pathlib import Path

import redis
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.api.deps import require_current_user
from app.services import state_store, storage
from app.services.cv_repository import (
    CvRecord,
    OfferNotFoundError,
    RepositoryError,
    get_repository,
    validate_offer_id,
)
from app.worker.tasks import process_cv

router = APIRouter(
    prefix="/uploads",
    tags=["uploads"],
    dependencies=[Depends(require_current_user)],
)
MAX_FILES_PER_REQUEST = 20


def enqueue_processing(file_id: str) -> str:
    """Wstawia CV do kolejki cv i zwraca identyfikator zadania Celery."""
    record = get_repository().get(file_id)
    state_store.write_progress(
        file_id,
        offer_id=record.offer_id,
        status="PENDING",
        step="queued",
        progress=0,
        error=None,
    )
    return process_cv.delay(file_id).id


@router.post("")
async def upload_cvs(
    offer_id: str = Form(...),
    files: list[UploadFile] = File(...),
) -> dict:
    """Przyjmuje wiele PDF/DOCX. Każdy plik jest oceniany osobno."""
    if not files or len(files) > MAX_FILES_PER_REQUEST:
        raise HTTPException(status_code=400, detail="W jednym żądaniu można wysłać od 1 do 20 plików.")
    try:
        validate_offer_id(offer_id)
        get_repository().ensure_offer(offer_id)
    except OfferNotFoundError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    except RepositoryError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc

    accepted: list[dict[str, str]] = []
    rejected: list[dict[str, str]] = []
    queue_failed = False
    for upload in files:
        label = _label(upload.filename)
        try:
            data = await _read_limited(upload)
            stored = storage.save_bytes(label, data)
            record = get_repository().add(
                CvRecord(
                    file_id=stored.file_id,
                    offer_id=offer_id,
                    original_name=stored.original_name,
                    content_type=stored.content_type,
                    size=stored.size,
                )
            )
        except (storage.StorageError, RepositoryError) as exc:
            rejected.append({"original_name": label, "error": exc.message})
            continue
        try:
            task_id = enqueue_processing(record.file_id)
        except Exception as exc:
            _drop_orphan(record.file_id)
            queue_failed = True
            rejected.append({"original_name": label, "error": f"Kolejka jest niedostępna. {exc}"})
            continue
        accepted.append(
            {
                "file_id": record.file_id,
                "offer_id": record.offer_id,
                "task_id": task_id,
                "original_name": record.original_name,
                "status": "PENDING",
                "step": "queued",
            }
        )

    payload = {"offer_id": offer_id, "accepted": accepted, "rejected": rejected}
    if queue_failed and not accepted:
        raise HTTPException(status_code=503, detail=payload)
    if not accepted:
        raise HTTPException(status_code=400, detail=payload)
    return payload


@router.get("/progress")
def offer_progress(offer_id: str) -> dict:
    """Zbiorczy postęp CV jednej oferty, żeby frontend nie odpytywał każdego pliku."""
    records = _records_for_offer(offer_id)
    items = [_progress_for(record) for record in records]
    return {
        "offer_id": offer_id,
        "total": len(items),
        "pending": sum(1 for item in items if item["status"] == "PENDING"),
        "processing": sum(1 for item in items if item["status"] == "PROCESSING"),
        "done": sum(1 for item in items if item["status"] == "DONE"),
        "failed": sum(1 for item in items if item["status"] == "FAILED"),
        "items": items,
    }


@router.get("")
def list_uploads(offer_id: str) -> dict:
    """Lista CV oferty razem z trwałym statusem i żywym postępem, jeśli Redis go ma."""
    records = _records_for_offer(offer_id)
    return {"offer_id": offer_id, "items": [_progress_for(record) for record in records]}


@router.get("/{file_id}/progress")
def upload_progress(file_id: str) -> dict:
    """Postęp jednego CV. Po wygaśnięciu klucza Redis wraca trwały status z repozytorium."""
    record = _existing(file_id)
    try:
        payload = state_store.read_progress(file_id)
    except redis.RedisError as exc:
        raise HTTPException(status_code=503, detail="Redis z postępem zadań jest niedostępny.") from exc
    if payload is None:
        return _progress_from_record(record)
    return payload


@router.get("/{file_id}/preview")
def preview_cv(file_id: str) -> FileResponse:
    """Podgląd oryginalnego CV w przeglądarce."""
    return _file_response(file_id, "inline")


@router.get("/{file_id}")
def download_cv(file_id: str) -> FileResponse:
    """Pobranie oryginalnego CV jako załącznika."""
    return _file_response(file_id, "attachment")


def _records_for_offer(offer_id: str) -> list[CvRecord]:
    try:
        return get_repository().list_for_offer(offer_id)
    except RepositoryError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc


def _existing(file_id: str) -> CvRecord:
    try:
        return get_repository().get(file_id)
    except RepositoryError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc


def _progress_for(record: CvRecord) -> dict:
    try:
        live = state_store.read_progress(record.file_id)
    except redis.RedisError:
        live = None
    if live is not None:
        return live
    return _progress_from_record(record)


def _progress_from_record(record: CvRecord) -> dict:
    progress = {"PENDING": 0, "PROCESSING": 0, "DONE": 100, "FAILED": 0}[record.status]
    step = {
        "PENDING": "queued",
        "PROCESSING": "analyzing",
        "DONE": "done",
        "FAILED": "failed",
    }[record.status]
    return {
        "file_id": record.file_id,
        "offer_id": record.offer_id,
        "status": record.status,
        "step": step,
        "progress": progress,
        "error": record.error_message,
    }


def _file_response(file_id: str, disposition: str) -> FileResponse:
    record = _existing(file_id)
    try:
        path = storage.cv_path(file_id)
    except storage.StorageError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    return FileResponse(
        path,
        media_type=record.content_type,
        filename=record.original_name,
        content_disposition_type=disposition,
        headers={"X-Content-Type-Options": "nosniff"},
    )


async def _read_limited(upload: UploadFile) -> bytes:
    limit = storage.max_bytes()
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(storage.CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise storage.StorageError("Plik przekracza dopuszczalny rozmiar.")
        chunks.append(chunk)
    return b"".join(chunks)


def _drop_orphan(file_id: str) -> None:
    storage.delete_cv(file_id)
    get_repository().delete(file_id)


def _label(filename: str | None) -> str:
    raw = (filename or "").replace("\\", "/").replace("\x00", "")
    base = Path(raw).name.strip()
    return base or "plik"

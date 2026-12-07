"""Masowy upload CV, podgląd oryginału i odczyt postępu kolejki."""

from __future__ import annotations

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.services import state_store, storage
from app.worker.tasks import process_cv

router = APIRouter(prefix="/uploads", tags=["uploads"])
MAX_FILES_PER_REQUEST = 20


def enqueue_processing(file_id: str) -> str:
    """Wstawia CV do kolejki cv i zwraca identyfikator zadania Celery."""
    state_store.write_progress(file_id, 0, "queued")
    return process_cv.delay(file_id).id


@router.post("")
async def upload_cvs(
    offer_id: str = Form(...),
    files: list[UploadFile] = File(...),
) -> dict:
    """Przyjmuje wiele PDF/DOCX i przypisuje każdy plik do podanej oferty."""
    if not files or len(files) > MAX_FILES_PER_REQUEST:
        raise HTTPException(status_code=400, detail="W jednym żądaniu można wysłać od 1 do 20 plików.")

    items: list[dict[str, str]] = []
    for upload in files:
        data = await upload.read()
        try:
            record = storage.save_cv(offer_id, upload.filename or "", data)
        except storage.StorageError as exc:
            raise HTTPException(status_code=400, detail=exc.message) from exc
        try:
            task_id = enqueue_processing(record.file_id)
        except Exception as exc:
            raise HTTPException(
                status_code=503,
                detail={"file_id": record.file_id, "error": "Kolejka jest niedostępna.", "reason": str(exc)},
            ) from exc
        items.append(
            {
                "file_id": record.file_id,
                "offer_id": record.offer_id,
                "task_id": task_id,
                "original_name": record.original_name,
                "step": "queued",
            }
        )
    return {"offer_id": offer_id, "items": items}


@router.get("")
def list_uploads(offer_id: str) -> dict:
    """Lista CV zapisanych dla jednej oferty."""
    try:
        records = storage.list_for_offer(offer_id)
    except storage.StorageError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    return {"offer_id": offer_id, "items": [record.to_dict() for record in records]}


@router.get("/{file_id}/progress")
def upload_progress(file_id: str) -> dict:
    """Postęp zadania w tle: queued, stored, waiting_for_model, checking_model, ready_for_parsing."""
    record = _existing(file_id)
    try:
        payload = state_store.read_progress(file_id)
    except redis_error() as exc:
        raise HTTPException(status_code=503, detail="Redis z postępem zadań jest niedostępny.") from exc
    if payload is None:
        return {"file_id": record.file_id, "offer_id": record.offer_id, "progress": 0, "step": "queued"}
    return payload


@router.get("/{file_id}/preview")
def preview_cv(file_id: str) -> FileResponse:
    """Podgląd oryginalnego CV w przeglądarce."""
    return _file_response(file_id, "inline")


@router.get("/{file_id}")
def download_cv(file_id: str) -> FileResponse:
    """Pobranie oryginalnego CV jako załącznika."""
    return _file_response(file_id, "attachment")


def _existing(file_id: str) -> storage.StoredCV:
    try:
        return storage.get_cv(file_id)
    except storage.StorageError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc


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
    )


def redis_error() -> type[Exception]:
    """Wyjątki połączenia z Redisem, bez importu ich w sygnaturze endpointu."""
    import redis

    return redis.RedisError

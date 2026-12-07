"""Fizyczny zapis binarnych CV. Metadane i status trzyma repozytorium."""

from __future__ import annotations

import io
import os
import re
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path

ALLOWED_EXTENSIONS = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
FILE_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
CHUNK_SIZE = 64 * 1024


class StorageError(Exception):
    """CV nie spełnia reguł zapisu albo nie ma go na dysku."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class StoredFile:
    """Wynik zapisu samego pliku, bez danych oferty i statusu analizy."""

    file_id: str
    original_name: str
    content_type: str
    size: int


def upload_root() -> Path:
    """Katalog na pliki. W Compose jest to wolumen /data/uploads."""
    return Path(os.getenv("UPLOAD_DIR", "/data/uploads"))


def max_bytes() -> int:
    """Górny rozmiar jednego CV. Domyślnie 10 MB."""
    return int(os.getenv("UPLOAD_MAX_BYTES", str(10 * 1024 * 1024)))


def save_bytes(original_name: str, data: bytes) -> StoredFile:
    """Zapisuje PDF albo DOCX pod losowym id. Nazwa z requestu nie jest ścieżką."""
    safe_name, extension = _safe_name(original_name)
    if len(data) == 0:
        raise StorageError("Plik jest pusty.")
    if len(data) > max_bytes():
        raise StorageError("Plik przekracza dopuszczalny rozmiar.")
    if not _signature_matches(extension, data):
        raise StorageError("Treść pliku nie jest poprawnym PDF albo DOCX.")

    file_id = uuid.uuid4().hex
    blob = upload_root() / "files"
    blob.mkdir(parents=True, exist_ok=True)
    (blob / file_id).write_bytes(data)
    return StoredFile(
        file_id=file_id,
        original_name=safe_name,
        content_type=ALLOWED_EXTENSIONS[extension],
        size=len(data),
    )


def cv_path(file_id: str) -> Path:
    """Zwraca ścieżkę treści CV albo błąd, gdy pliku nie ma."""
    path = _blob_path(file_id)
    if not path.is_file():
        raise StorageError("Nie ma takiego CV.")
    return path


def delete_cv(file_id: str) -> None:
    """Usuwa binarną treść CV. Brak pliku nie jest błędem."""
    path = _blob_path(file_id)
    if path.is_file():
        path.unlink()


def _safe_name(original_name: str) -> tuple[str, str]:
    normalized = (original_name or "").replace("\\", "/").replace("\x00", "")
    base = Path(normalized).name.strip()
    extension = Path(base).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise StorageError("Dozwolone są tylko pliki PDF i DOCX.")
    if not base or base in {".", ".."}:
        raise StorageError("Brak nazwy pliku.")
    return base, extension


def _signature_matches(extension: str, data: bytes) -> bool:
    if extension == ".pdf":
        return data.startswith(b"%PDF")
    if extension == ".docx":
        return _is_docx(data)
    return False


def _is_docx(data: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return "word/document.xml" in archive.namelist()
    except zipfile.BadZipFile:
        return False


def _blob_path(file_id: str) -> Path:
    if not FILE_ID_PATTERN.fullmatch(file_id or ""):
        raise StorageError("Nie ma takiego CV.")
    return upload_root() / "files" / file_id

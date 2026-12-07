"""Lokalny zapis oryginalnych CV przypisanych do oferty pracy."""

from __future__ import annotations

import json
import os
import re
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

ALLOWED_EXTENSIONS = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
OFFER_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
FILE_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")


class StorageError(Exception):
    """CV nie spełnia reguł zapisu albo nie ma go na dysku."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class StoredCV:
    """Metadane pliku CV trzymane obok treści w katalogu uploadów."""

    file_id: str
    offer_id: str
    original_name: str
    content_type: str
    size: int

    def to_dict(self) -> dict[str, str | int]:
        return asdict(self)


def upload_root() -> Path:
    """Katalog na pliki. W Compose jest to wolumen /data/uploads."""
    return Path(os.getenv("UPLOAD_DIR", "/data/uploads"))


def max_bytes() -> int:
    """Górny rozmiar jednego CV. Domyślnie 10 MB."""
    return int(os.getenv("UPLOAD_MAX_BYTES", str(10 * 1024 * 1024)))


def save_cv(offer_id: str, original_name: str, data: bytes) -> StoredCV:
    """Zapisuje PDF albo DOCX pod losowym id i wiąże go z ofertą."""
    offer = _require_offer_id(offer_id)
    safe_name, extension = _safe_name(original_name)
    if len(data) == 0:
        raise StorageError("Plik jest pusty.")
    if len(data) > max_bytes():
        raise StorageError("Plik przekracza dopuszczalny rozmiar.")
    if not _signature_matches(extension, data):
        raise StorageError("Treść pliku nie jest poprawnym PDF albo DOCX.")

    file_id = uuid.uuid4().hex
    root = upload_root()
    index = root / "index"
    blobs = root / "files"
    index.mkdir(parents=True, exist_ok=True)
    blobs.mkdir(parents=True, exist_ok=True)

    record = StoredCV(
        file_id=file_id,
        offer_id=offer,
        original_name=safe_name,
        content_type=ALLOWED_EXTENSIONS[extension],
        size=len(data),
    )
    blob_path = blobs / file_id
    meta_path = index / f"{file_id}.json"
    blob_path.write_bytes(data)
    meta_path.write_text(json.dumps(record.to_dict()), encoding="utf-8")
    return record


def get_cv(file_id: str) -> StoredCV:
    """Wczytuje metadane CV po identyfikatorze pliku."""
    meta_path = _meta_path(file_id)
    if not meta_path.is_file():
        raise StorageError("Nie ma takiego CV.")
    payload = json.loads(meta_path.read_text(encoding="utf-8"))
    return StoredCV(**payload)


def cv_path(file_id: str) -> Path:
    """Zwraca ścieżkę treści CV albo błąd, gdy pliku nie ma."""
    record = get_cv(file_id)
    path = upload_root() / "files" / record.file_id
    if not path.is_file():
        raise StorageError("Nie ma takiego CV.")
    return path


def list_for_offer(offer_id: str) -> list[StoredCV]:
    """Zwraca CV przypisane do jednej oferty."""
    offer = _require_offer_id(offer_id)
    index = upload_root() / "index"
    if not index.is_dir():
        return []
    records: list[StoredCV] = []
    for meta_path in sorted(index.glob("*.json")):
        payload = json.loads(meta_path.read_text(encoding="utf-8"))
        record = StoredCV(**payload)
        if record.offer_id == offer:
            records.append(record)
    return records


def _require_offer_id(offer_id: str) -> str:
    if not OFFER_ID_PATTERN.fullmatch(offer_id or ""):
        raise StorageError("Identyfikator oferty zawiera niedozwolone znaki.")
    return offer_id


def _safe_name(original_name: str) -> tuple[str, str]:
    base = Path(original_name or "").name.replace("\x00", "").strip()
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
        return data.startswith(b"PK\x03\x04")
    return False


def _meta_path(file_id: str) -> Path:
    if not FILE_ID_PATTERN.fullmatch(file_id or ""):
        raise StorageError("Nie ma takiego CV.")
    return upload_root() / "index" / f"{file_id}.json"

"""Metadane CV i trwały status analizy.

Adapter JSON jest przejściowy, do mergu modeli SQLAlchemy Osoby 1.
Docelowy driver PostgreSQL to psycopg w wersji 3 (`psycopg[binary]`), nie psycopg2.
Po wpięciu modeli: usunąć `index/*.json`, sprawdzać istnienie oferty (brak = 404)
i trzymać status w PostgreSQL. Redis zostaje tylko przy bieżącym procencie.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from typing import Protocol

from app.services.storage import upload_root

OFFER_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
FILE_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
STATUSES = ("PENDING", "PROCESSING", "DONE", "FAILED")


class RepositoryError(Exception):
    """Metadanych CV nie da się zapisać albo rekordu nie ma."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


@dataclass
class CvRecord:
    """Rekord CV widoczny dla API i workera niezależnie od miejsca zapisu."""

    file_id: str
    offer_id: str
    original_name: str
    content_type: str
    size: int
    status: str = "PENDING"
    error_message: str | None = None

    def to_dict(self) -> dict[str, str | int | None]:
        return asdict(self)


class CvRepository(Protocol):
    """Kontrakt pod JSON na teraz i SQLAlchemy po modelach Osoby 1."""

    def add(self, record: CvRecord) -> CvRecord:
        """Zapisuje nowe CV w statusie PENDING."""

    def get(self, file_id: str) -> CvRecord:
        """Zwraca rekord albo rzuca RepositoryError."""

    def list_for_offer(self, offer_id: str) -> list[CvRecord]:
        """CV jednej oferty."""

    def update_status(self, file_id: str, status: str, error_message: str | None) -> CvRecord:
        """Utrwala PENDING, PROCESSING, DONE albo FAILED."""

    def delete(self, file_id: str) -> None:
        """Usuwa metadane. Plik binarny usuwa warstwa storage."""


def validate_offer_id(offer_id: str) -> str:
    """Sprawdza kształt identyfikatora oferty. Istnienie wiersza sprawdzi adapter SQL."""
    if not OFFER_ID_PATTERN.fullmatch(offer_id or ""):
        raise RepositoryError("Identyfikator oferty zawiera niedozwolone znaki.")
    return offer_id


class JsonCvRepository:
    """Tymczasowy adapter plikowy. Skanuje `index/*.json` do czasu tabeli w PostgreSQL."""

    def add(self, record: CvRecord) -> CvRecord:
        validate_offer_id(record.offer_id)
        _require_status(record.status)
        path = _meta_path(record.file_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record.to_dict()), encoding="utf-8")
        return record

    def get(self, file_id: str) -> CvRecord:
        path = _meta_path(file_id)
        if not path.is_file():
            raise RepositoryError("Nie ma takiego CV.")
        return CvRecord(**json.loads(path.read_text(encoding="utf-8")))

    def list_for_offer(self, offer_id: str) -> list[CvRecord]:
        offer = validate_offer_id(offer_id)
        index = upload_root() / "index"
        if not index.is_dir():
            return []
        records: list[CvRecord] = []
        for path in sorted(index.glob("*.json")):
            record = CvRecord(**json.loads(path.read_text(encoding="utf-8")))
            if record.offer_id == offer:
                records.append(record)
        return records

    def update_status(self, file_id: str, status: str, error_message: str | None) -> CvRecord:
        _require_status(status)
        record = self.get(file_id)
        record.status = status
        record.error_message = error_message
        _meta_path(file_id).write_text(json.dumps(record.to_dict()), encoding="utf-8")
        return record

    def delete(self, file_id: str) -> None:
        path = _meta_path(file_id)
        if path.is_file():
            path.unlink()


class SqlCvRepository:
    """Szkic pod SQLAlchemy. Nie jest wybrany, dopóki Osoba 1 nie wstawi modeli.

    Oczekiwane kolumny: file_id, offer_id, original_name, content_type, size,
    status, error_message. `offer_id` musi wskazywać istniejącą ofertę, inaczej 404.
    URL bazy jest w DATABASE_URL i używa sterownika postgresql+psycopg.
    """

    def __init__(self, database_url: str | None = None) -> None:
        self.database_url = database_url or os.getenv("DATABASE_URL", "")

    def add(self, record: CvRecord) -> CvRecord:
        return self._unavailable()

    def get(self, file_id: str) -> CvRecord:
        return self._unavailable()

    def list_for_offer(self, offer_id: str) -> list[CvRecord]:
        return self._unavailable()

    def update_status(self, file_id: str, status: str, error_message: str | None) -> CvRecord:
        return self._unavailable()

    def delete(self, file_id: str) -> None:
        self._unavailable()

    def _unavailable(self) -> CvRecord:
        raise RepositoryError(
            "Modele SQLAlchemy Osoby 1 nie są jeszcze wpięte. "
            "Aktywny jest adapter JSON. Docelowy pakiet to psycopg[binary], nie psycopg2."
        )


def get_repository() -> CvRepository:
    """JSON do czasu CV_REPOSITORY=sql i modeli Osoby 1."""
    if os.getenv("CV_REPOSITORY", "json") == "sql":
        return SqlCvRepository()
    return JsonCvRepository()


def _require_status(status: str) -> None:
    if status not in STATUSES:
        raise RepositoryError("Niedozwolony status analizy CV.")


def _meta_path(file_id: str):
    if not FILE_ID_PATTERN.fullmatch(file_id or ""):
        raise RepositoryError("Nie ma takiego CV.")
    return upload_root() / "index" / f"{file_id}.json"

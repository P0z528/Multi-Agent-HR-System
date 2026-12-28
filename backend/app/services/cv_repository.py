"""Metadane CV i trwały status analizy.

`JsonCvRepository` zostaje dla testów jednostkowych (`CV_REPOSITORY=json`).
`SqlCvRepository` zapisuje tabelę `cv_documents` przez SQLAlchemy i sterownik
psycopg w wersji 3. Brak oferty w `job_offers` kończy się `OfferNotFoundError`.
Redis zostaje tylko przy bieżącym procencie postępu.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.db.session import get_session_factory
from app.models.cv_document import CvDocument
from app.models.offer import JobOffer
from app.services.storage import upload_root

OFFER_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
FILE_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
STATUSES = ("PENDING", "PROCESSING", "DONE", "FAILED")


class RepositoryError(Exception):
    """Metadanych CV nie da się zapisać albo rekordu nie ma."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class OfferNotFoundError(RepositoryError):
    """`offer_id` ma poprawny kształt, ale nie ma takiego wiersza w `job_offers`."""

    def __init__(self) -> None:
        super().__init__("Nie ma takiej oferty.")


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

    def ensure_offer(self, offer_id: str) -> None:
        """Sprawdza identyfikator oferty przed przyjęciem plików."""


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

    def ensure_offer(self, offer_id: str) -> None:
        validate_offer_id(offer_id)


class SqlCvRepository:
    """Trwały adapter tabeli `cv_documents`.

    Kolumny: file_id, offer_id, original_name, content_type, size, status,
    error_message. `offer_id` musi wskazywać istniejącą ofertę.
    Połączenie bierze się z DATABASE_URL i sterownika postgresql+psycopg.
    """

    def __init__(self, database_url: str | None = None) -> None:
        self.database_url = database_url or os.getenv("DATABASE_URL", "")

    def add(self, record: CvRecord) -> CvRecord:
        """Zapisuje nowe CV po sprawdzeniu, że oferta istnieje."""
        self.ensure_offer(record.offer_id)
        _require_status(record.status)
        session = get_session_factory()()
        try:
            session.add(
                CvDocument(
                    file_id=record.file_id,
                    offer_id=record.offer_id,
                    original_name=record.original_name,
                    content_type=record.content_type,
                    size=record.size,
                    status=record.status,
                    error_message=record.error_message,
                )
            )
            session.commit()
        except SQLAlchemyError as exc:
            session.rollback()
            raise RepositoryError("Nie udało się zapisać CV w bazie.") from exc
        finally:
            session.close()
        return record

    def get(self, file_id: str) -> CvRecord:
        """Zwraca rekord z PostgreSQL albo rzuca RepositoryError."""
        _require_file_id(file_id)
        session = get_session_factory()()
        try:
            document = session.get(CvDocument, file_id)
        finally:
            session.close()
        if document is None:
            raise RepositoryError("Nie ma takiego CV.")
        return _record_from_document(document)

    def list_for_offer(self, offer_id: str) -> list[CvRecord]:
        """CV jednej oferty, od najstarszego wpisu."""
        offer = validate_offer_id(offer_id)
        session = get_session_factory()()
        try:
            documents = session.scalars(
                select(CvDocument)
                .where(CvDocument.offer_id == offer)
                .order_by(CvDocument.created_at)
            ).all()
        finally:
            session.close()
        return [_record_from_document(document) for document in documents]

    def update_status(self, file_id: str, status: str, error_message: str | None) -> CvRecord:
        """Utrwala PENDING, PROCESSING, DONE albo FAILED w `cv_documents`."""
        _require_status(status)
        _require_file_id(file_id)
        session = get_session_factory()()
        try:
            document = session.get(CvDocument, file_id)
            if document is None:
                raise RepositoryError("Nie ma takiego CV.")
            document.status = status
            document.error_message = error_message
            session.commit()
            session.refresh(document)
            return _record_from_document(document)
        except SQLAlchemyError as exc:
            session.rollback()
            raise RepositoryError("Nie udało się zapisać statusu CV.") from exc
        finally:
            session.close()

    def delete(self, file_id: str) -> None:
        """Usuwa metadane CV. Brak wiersza nie jest błędem."""
        if not FILE_ID_PATTERN.fullmatch(file_id or ""):
            return
        session = get_session_factory()()
        try:
            document = session.get(CvDocument, file_id)
            if document is not None:
                session.delete(document)
                session.commit()
        except SQLAlchemyError as exc:
            session.rollback()
            raise RepositoryError("Nie udało się usunąć CV z bazy.") from exc
        finally:
            session.close()

    def ensure_offer(self, offer_id: str) -> None:
        """Brak oferty w `job_offers` zgłasza OfferNotFoundError."""
        validate_offer_id(offer_id)
        session = get_session_factory()()
        try:
            offer = session.get(JobOffer, offer_id)
        finally:
            session.close()
        if offer is None:
            raise OfferNotFoundError()


def get_repository() -> CvRepository:
    """Wybiera adapter SQL przy CV_REPOSITORY=sql, w przeciwnym razie JSON."""
    if os.getenv("CV_REPOSITORY", "json") == "sql":
        return SqlCvRepository()
    return JsonCvRepository()


def _record_from_document(document: CvDocument) -> CvRecord:
    return CvRecord(
        file_id=document.file_id,
        offer_id=document.offer_id,
        original_name=document.original_name,
        content_type=document.content_type,
        size=document.size,
        status=document.status,
        error_message=document.error_message,
    )


def _require_file_id(file_id: str) -> None:
    if not FILE_ID_PATTERN.fullmatch(file_id or ""):
        raise RepositoryError("Nie ma takiego CV.")


def _require_status(status: str) -> None:
    if status not in STATUSES:
        raise RepositoryError("Niedozwolony status analizy CV.")


def _meta_path(file_id: str):
    if not FILE_ID_PATTERN.fullmatch(file_id or ""):
        raise RepositoryError("Nie ma takiego CV.")
    return upload_root() / "index" / f"{file_id}.json"

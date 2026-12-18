"""Wspólne typy i funkcje pomocnicze dla modeli SQLAlchemy."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB

JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")


def new_id() -> str:
    """Generuje 32-znakowy identyfikator UUID bez myślników."""
    return uuid.uuid4().hex


def utcnow() -> datetime:
    """Zwraca bieżący czas UTC ze strefą czasową."""
    return datetime.now(UTC)
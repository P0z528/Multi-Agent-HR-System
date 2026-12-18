"""Klasa bazowa dla modeli SQLAlchemy."""

from __future__ import annotations
from sqlalchemy.orm import DeclarativeBase

class Base(DeclarativeBase):
    """Wspólna klasa bazowa dla wszystkich tabel ORM."""
"""Konfiguracja silnika SQLAlchemy i sesji bazodanowych."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.config import database_url

_engine: Engine | None = None
_engine_url: str | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    """Zwraca współdzielony silnik SQLAlchemy dla aktualnego DATABASE_URL."""
    global _engine, _engine_url, _session_factory
    url = database_url()
    if _engine is None or _engine_url != url:
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        _engine = create_engine(url, pool_pre_ping=True, connect_args=connect_args)
        if url.startswith("sqlite"):
            _enable_sqlite_foreign_keys(_engine)
        _engine_url = url
        _session_factory = sessionmaker(
            bind=_engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Zwraca fabrykę sesji SQLAlchemy powiązaną z aktywnym silnikiem."""
    engine = get_engine()
    if _session_factory is None:
        return sessionmaker(
            bind=engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _session_factory


def _enable_sqlite_foreign_keys(engine: Engine) -> None:
    """Włącza klucze obce w SQLite używanym przez testy."""

    @event.listens_for(engine, "connect")
    def _set_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def get_db() -> Generator[Session, None, None]:
    """Zależność FastAPI udostępniająca sesję DB na czas obsługi żądania."""
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()
"""Wspólna baza SQLite i konto demo dla testów API."""

from __future__ import annotations

import os

import pytest
from sqlalchemy import select

import app.db.session as session_module
from app.db.bootstrap import prepare_database
from app.models.user import User
from app.services.security import DEMO_EMAIL, create_access_token


@pytest.fixture(scope="session", autouse=True)
def _test_database(tmp_path_factory):
    """Testy nie łączą się z PostgreSQL z Dockera. Adapter CV zostaje przy JSON."""
    db_path = tmp_path_factory.mktemp("db") / "hr.db"
    os.environ["DATABASE_URL"] = "sqlite:///" + db_path.resolve().as_posix()
    os.environ["JWT_SECRET_KEY"] = "test-secret-key-with-32-bytes-min"
    os.environ.pop("CV_REPOSITORY", None)
    _reset_engine()
    prepare_database()
    yield
    _reset_engine()


def auth_headers() -> dict[str, str]:
    """Zwraca nagłówek Bearer z tokenem konta demo."""
    session = session_module.get_session_factory()()
    try:
        user = session.scalar(select(User).where(User.email == DEMO_EMAIL))
    finally:
        session.close()
    if user is None:
        raise RuntimeError("Brak konta demo w bazie testowej.")
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


def _reset_engine() -> None:
    if session_module._engine is not None:
        session_module._engine.dispose()
    session_module._engine = None
    session_module._engine_url = None
    session_module._session_factory = None

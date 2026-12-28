"""Migracje Alembic i konto demo uruchamiane przy starcie API."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import select

from app.db.session import get_session_factory
from app.models.user import User
from app.services.security import DEMO_EMAIL, DEMO_FULL_NAME, DEMO_PASSWORD, hash_password

BACKEND_ROOT = Path(__file__).resolve().parents[2]


def prepare_database() -> None:
    """Nakłada migracje i zakłada konto demo, jeśli jeszcze go nie ma."""
    upgrade_schema()
    seed_demo_user()


def upgrade_schema() -> None:
    """Uruchamia `alembic upgrade head` na aktualnym DATABASE_URL."""
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    command.upgrade(config, "head")


def seed_demo_user() -> None:
    """Tworzy konto `admin@hr.local`, żeby dało się zalogować od razu po starcie."""
    session = get_session_factory()()
    try:
        existing = session.scalar(select(User).where(User.email == DEMO_EMAIL))
        if existing is not None:
            return
        session.add(
            User(
                email=DEMO_EMAIL,
                password_hash=hash_password(DEMO_PASSWORD),
                full_name=DEMO_FULL_NAME,
            )
        )
        session.commit()
    finally:
        session.close()

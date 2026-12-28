"""Haszowanie haseł bcrypt i tokeny JWT dla kont rekruterów."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

DEMO_EMAIL = "admin@hr.local"
DEMO_PASSWORD = "admin123"
DEMO_FULL_NAME = "Administrator HR"


def hash_password(password: str) -> str:
    """Zwraca hash bcrypt hasła w postaci tekstu."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Sprawdza hasło względem zapisanego hasha bcrypt."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user_id: str) -> str:
    """Buduje token JWT z identyfikatorem użytkownika i czasem wygaśnięcia."""
    minutes = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))
    payload = {
        "sub": user_id,
        "exp": datetime.now(UTC) + timedelta(minutes=minutes),
    }
    return jwt.encode(payload, _secret(), algorithm=_algorithm())


def decode_access_token(token: str) -> str:
    """Zwraca identyfikator użytkownika z poprawnego tokenu albo rzuca ValueError."""
    try:
        payload = jwt.decode(token, _secret(), algorithms=[_algorithm()])
    except jwt.PyJWTError as exc:
        raise ValueError("Nieprawidłowy token.") from exc
    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject:
        raise ValueError("Nieprawidłowy token.")
    return subject


def _secret() -> str:
    return os.getenv("JWT_SECRET_KEY", "change-me-in-local-env")


def _algorithm() -> str:
    return os.getenv("JWT_ALGORITHM", "HS256")

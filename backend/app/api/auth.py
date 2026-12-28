"""Rejestracja, logowanie JWT i odczyt zalogowanego rekrutera."""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AfterValidator, BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_current_user
from app.db.session import get_db
from app.models.user import User
from app.services.security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])
_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_email(value: str) -> str:
    """Sprowadza e-mail do małych liter i dopuszcza domenę konta demo `.local`."""
    email = value.strip().lower()
    if len(email) > 255 or _EMAIL_PATTERN.fullmatch(email) is None:
        raise ValueError("Nieprawidłowy adres e-mail.")
    return email


EmailAddress = Annotated[str, AfterValidator(_normalize_email)]


class RegisterRequest(BaseModel):
    """Dane nowego konta rekrutera."""

    email: EmailAddress
    password: str = Field(min_length=6, max_length=72)
    full_name: str = Field(min_length=1, max_length=255)


class LoginRequest(BaseModel):
    """Dane logowania zwykłym JSON-em."""

    email: EmailAddress
    password: str = Field(min_length=1, max_length=72)


class UserOut(BaseModel):
    """Publiczne dane konta bez hasha hasła."""

    id: str
    email: str
    full_name: str


class LoginResponse(BaseModel):
    """Token dostępu i konto zalogowanego rekrutera."""

    access_token: str
    token_type: str = "bearer"
    user: UserOut


@router.post("/register", status_code=201, summary="Rejestracja rekrutera")
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> UserOut:
    """Zakłada konto. Zajęty adres e-mail zwraca 409."""
    email = payload.email.lower()
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(status_code=409, detail="Konto z tym adresem e-mail już istnieje.")
    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _user_out(user)


@router.post("/login", summary="Logowanie JWT")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    """Zwraca token Bearer. Błędne hasło albo nieznany e-mail zwraca 401."""
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Nieprawidłowy e-mail lub hasło.")
    return LoginResponse(access_token=create_access_token(user.id), user=_user_out(user))


@router.get("/me", summary="Zalogowany rekruter")
def me(current: dict[str, str] = Depends(require_current_user)) -> UserOut:
    """Zwraca konto wskazane przez token JWT."""
    return UserOut(id=current["id"], email=current["email"], full_name=current["full_name"])


def _user_out(user: User) -> UserOut:
    return UserOut(id=user.id, email=user.email, full_name=user.full_name)

"""Weryfikacja tokenu JWT dla chronionych endpointów."""

from __future__ import annotations

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.db.session import get_session_factory
from app.models.user import User
from app.services.security import decode_access_token

_bearer = HTTPBearer(auto_error=False)


def require_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict[str, str]:
    """Odrzuca żądanie bez poprawnego podpisu JWT i zwraca konto rekrutera."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Unauthorized")
    token = credentials.credentials.strip()
    if not token:
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        user_id = decode_access_token(token)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Unauthorized") from exc

    session = get_session_factory()()
    try:
        user = session.get(User, user_id)
    finally:
        session.close()
    if user is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    return {"id": user.id, "email": user.email, "full_name": user.full_name}

"""Tymczasowa bramka JWT do czasu `app.api.auth` Osoby 1 (Etap 4).

Po mergu auth wystarczy podmienić `require_current_user` na funkcję z tamtego modułu.
Do tego momentu endpointy CV wymagają samego nagłówka `Authorization: Bearer <token>`.
"""

from __future__ import annotations

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

_bearer = HTTPBearer(auto_error=False)


def require_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict[str, str]:
    """Odrzuca żądanie bez nagłówka Bearer. Nie weryfikuje jeszcze podpisu JWT."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Unauthorized")
    if not credentials.credentials.strip():
        raise HTTPException(status_code=401, detail="Unauthorized")
    return {"token": credentials.credentials}

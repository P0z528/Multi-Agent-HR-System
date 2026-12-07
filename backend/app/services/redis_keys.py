"""Układ kluczy Redis dla cache publicznego API GitHuba.

Cache zajmuje bazę 2 (REDIS_CACHE_URL). Broker Celery jest w bazie 0,
a wyniki zadań i postęp CV w bazie 1. Dzięki temu wygasanie cache
nie usuwa kolejki ani statusów wgranych plików.
"""

from __future__ import annotations

import re

GITHUB_PROFILE_TTL_SECONDS = 60 * 60
GITHUB_REPOS_TTL_SECONDS = 30 * 60
_LOGIN_PATTERN = re.compile(r"^[A-Za-z0-9-]{1,39}$")


def github_profile_key(login: str) -> str:
    """Klucz profilu użytkownika. TTL: GITHUB_PROFILE_TTL_SECONDS."""
    return f"github:user:{_login(login)}:profile"


def github_repos_key(login: str) -> str:
    """Klucz listy repozytoriów użytkownika. TTL: GITHUB_REPOS_TTL_SECONDS."""
    return f"github:user:{_login(login)}:repos"


def _login(login: str) -> str:
    if not _LOGIN_PATTERN.fullmatch(login or ""):
        raise ValueError("Login GitHub jest pusty albo zawiera niedozwolony znak.")
    return login

"""Odczyt konfiguracji w czasie wywołania, nie przy imporcie modułu."""

from __future__ import annotations

import os

_DEFAULT_ORIGINS = "http://127.0.0.1:8080,http://localhost:8080,http://localhost:5173"


def ollama_base_url() -> str:
    """Adres Ollamy w sieci Dockera."""
    return os.getenv("OLLAMA_BASE_URL", "http://ollama:11434").rstrip("/")


def ollama_model() -> str:
    """Nazwa modelu brana wyłącznie ze zmiennej OLLAMA_MODEL."""
    return os.getenv("OLLAMA_MODEL", "qwen2.5:7b")


def ollama_num_ctx() -> int:
    """Rozmiar okna kontekstu LLM (domyślnie 4096 pod karty 8 GB VRAM i 16 GB RAM)."""
    return int(os.getenv("OLLAMA_NUM_CTX", "4096"))


def ollama_timeout_seconds() -> float:
    """Timeout pojedynczego wywołania lokalnego serwera Ollama w sekundach."""
    return float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "120"))


def cors_origins() -> list[str]:
    """Originy frontendu dopuszczone do API."""
    raw = os.getenv("CORS_ORIGINS", _DEFAULT_ORIGINS)
    return [item.strip() for item in raw.split(",") if item.strip()]


def database_url() -> str:
    """Adres połączenia z bazą danych PostgreSQL (sterownik psycopg v3)."""
    return os.getenv("DATABASE_URL", "postgresql+psycopg://hr:hr@postgres:5432/hr_assistant",)
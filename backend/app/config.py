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


def cors_origins() -> list[str]:
    """Originy frontendu dopuszczone do API."""
    raw = os.getenv("CORS_ORIGINS", _DEFAULT_ORIGINS)
    return [item.strip() for item in raw.split(",") if item.strip()]

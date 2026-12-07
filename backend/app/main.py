"""API asystenta rekrutacji. Endpointy ofert i auth dokładają pozostali członkowie zespołu."""

import os

import httpx
from fastapi import FastAPI

from app.api.uploads import router as uploads_router

app = FastAPI(title="Asystent Rekrutacji API")
app.include_router(uploads_router)

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://ollama:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")


def _ollama_status() -> str:
    """Mówi, czy kontener Ollamy odpowiada w sieci Dockera."""
    try:
        response = httpx.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=2.0)
        response.raise_for_status()
    except httpx.HTTPError:
        return "unreachable"
    return "reachable"


@app.get("/health")
def health() -> dict[str, str]:
    """Stan API i widoczność usługi Ollama."""
    return {
        "status": "ok",
        "ollama": _ollama_status(),
        "ollama_base_url": OLLAMA_BASE_URL,
        "ollama_model": OLLAMA_MODEL,
    }

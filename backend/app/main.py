import os

import httpx
from fastapi import FastAPI

app = FastAPI(title="Asystent Rekrutacji API")

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")


def _ollama_status() -> str:
    try:
        response = httpx.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=2.0)
        response.raise_for_status()
    except httpx.HTTPError:
        return "unreachable"
    return "reachable"


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "ollama": _ollama_status(),
        "ollama_base_url": OLLAMA_BASE_URL,
        "ollama_model": OLLAMA_MODEL,
    }

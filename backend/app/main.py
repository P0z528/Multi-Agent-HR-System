"""API asystenta rekrutacji. Endpointy ofert i auth dokładają pozostali członkowie zespołu."""

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.uploads import router as uploads_router
from app.config import cors_origins, ollama_base_url, ollama_model

app = FastAPI(title="Asystent Rekrutacji API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(uploads_router)


def _ollama_status() -> str:
    """Mówi, czy kontener Ollamy odpowiada w sieci Dockera."""
    try:
        response = httpx.get(f"{ollama_base_url()}/api/tags", timeout=2.0)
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
        "ollama_base_url": ollama_base_url(),
        "ollama_model": ollama_model(),
    }

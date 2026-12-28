"""API asystenta rekrutacji: logowanie, oferty i upload CV."""

from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.offers import router as offers_router
from app.api.uploads import router as uploads_router
from app.config import cors_origins, ollama_base_url, ollama_model
from app.db.bootstrap import prepare_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Przy starcie nakłada migracje i zakłada konto demo."""
    prepare_database()
    yield


app = FastAPI(title="Asystent Rekrutacji API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth_router)
app.include_router(offers_router)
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

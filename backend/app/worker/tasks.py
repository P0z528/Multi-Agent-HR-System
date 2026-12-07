import os

import httpx

from app.worker.celery_app import celery_app


@celery_app.task(name="worker.ping")
def ping() -> str:
    return "pong"


@celery_app.task(name="worker.check_ollama")
def check_ollama() -> dict:
    base_url = os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434").rstrip("/")
    model = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
    try:
        response = httpx.get(f"{base_url}/api/tags", timeout=3.0)
        response.raise_for_status()
        names = [item.get("name") for item in response.json().get("models", [])]
    except httpx.HTTPError as exc:
        return {"reachable": False, "model": model, "error": str(exc)}
    return {
        "reachable": True,
        "model": model,
        "model_present": model in names,
        "models": names,
    }

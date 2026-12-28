import httpx
from fastapi.testclient import TestClient

from app.main import app


def test_health_when_ollama_answers(monkeypatch):
    class Response:
        def raise_for_status(self):
            return None

    monkeypatch.setenv("OLLAMA_MODEL", "mistral")
    monkeypatch.setattr("app.main.httpx.get", lambda *args, **kwargs: Response())
    with TestClient(app) as client:
        body = client.get("/health").json()
    assert body["ollama"] == "reachable"
    assert body["ollama_model"] == "mistral"


def test_health_when_ollama_is_down(monkeypatch):
    def boom(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr("app.main.httpx.get", boom)
    with TestClient(app) as client:
        body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["ollama"] == "unreachable"

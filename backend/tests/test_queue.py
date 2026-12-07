import fakeredis
import httpx
import pytest
from celery.exceptions import Retry

from app.services import redis_keys, state_store, storage
from app.services.cv_repository import CvRecord, get_repository
from app.worker import tasks
from app.worker.tasks import process_cv


def _store_pdf(offer_id: str = "oferta-1") -> str:
    stored = storage.save_bytes("cv.pdf", b"%PDF-1.4\n")
    get_repository().add(
        CvRecord(
            file_id=stored.file_id,
            offer_id=offer_id,
            original_name=stored.original_name,
            content_type=stored.content_type,
            size=stored.size,
        )
    )
    return stored.file_id


def _use_fake_redis(monkeypatch):
    fake = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr(state_store, "client", lambda: fake)
    return fake


def _ollama(names):
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"models": [{"name": name} for name in names]}

    return lambda *args, **kwargs: Response()


def test_github_cache_keys_and_ttl():
    assert redis_keys.github_profile_key("octocat") == "github:user:octocat:profile"
    assert redis_keys.github_repos_key("octocat") == "github:user:octocat:repos"
    assert redis_keys.GITHUB_PROFILE_TTL_SECONDS == 3600
    assert redis_keys.GITHUB_REPOS_TTL_SECONDS == 1800


def test_second_model_slot_is_rejected(monkeypatch):
    _use_fake_redis(monkeypatch)
    assert state_store.acquire_slot(limit=1) is True
    assert state_store.acquire_slot(limit=1) is False
    state_store.release_slot()
    assert state_store.acquire_slot(limit=1) is True


def test_slot_ttl_defaults_to_twenty_minutes(monkeypatch):
    monkeypatch.delenv("LLM_SLOT_TTL_SECONDS", raising=False)
    seen = {}

    class Probe:
        def eval(self, script, numkeys, key, ttl, limit):
            seen["ttl"] = int(ttl)
            seen["limit"] = int(limit)
            return 1

    monkeypatch.setattr(state_store, "client", lambda: Probe())
    assert state_store.acquire_slot(limit=2) is True
    assert seen == {"ttl": 1200, "limit": 2}


def test_process_cv_reports_done(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    _use_fake_redis(monkeypatch)
    monkeypatch.setattr("app.worker.tasks.httpx.get", _ollama(["qwen2.5:7b"]))
    file_id = _store_pdf()

    result = process_cv.apply(args=[file_id]).get()
    progress = state_store.read_progress(file_id)

    assert result["status"] == "DONE"
    assert result["step"] == "done"
    assert result["error"] is None
    assert progress["progress"] == 100
    assert get_repository().get(file_id).status == "DONE"


def test_model_without_tag_matches_latest(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("OLLAMA_MODEL", "mistral")
    _use_fake_redis(monkeypatch)
    monkeypatch.setattr("app.worker.tasks.httpx.get", _ollama(["mistral:latest"]))
    file_id = _store_pdf()

    result = process_cv.apply(args=[file_id]).get()
    assert result["status"] == "DONE"


def test_process_cv_retries_when_slot_is_taken(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    _use_fake_redis(monkeypatch)
    monkeypatch.setattr(state_store, "acquire_slot", lambda *args, **kwargs: False)
    file_id = _store_pdf()

    with pytest.raises(Retry):
        process_cv(file_id)
    progress = state_store.read_progress(file_id)
    assert progress["status"] == "PROCESSING"
    assert progress["step"] == "waiting_for_model"


def test_unreachable_ollama_is_a_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    _use_fake_redis(monkeypatch)

    def boom(*args, **kwargs):
        raise httpx.ConnectError("brak polaczenia")

    monkeypatch.setattr("app.worker.tasks.httpx.get", boom)
    file_id = _store_pdf()
    result = process_cv.apply(args=[file_id]).get()

    assert result["status"] == "FAILED"
    assert result["step"] == "failed"
    assert result["progress"] != 100
    assert "brak polaczenia" in result["error"]
    assert state_store.acquire_slot(limit=1) is True


def test_missing_model_is_a_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    _use_fake_redis(monkeypatch)
    monkeypatch.setattr("app.worker.tasks.httpx.get", _ollama(["inna:latest"]))
    file_id = _store_pdf()
    result = process_cv.apply(args=[file_id]).get()

    assert result["status"] == "FAILED"
    assert result["progress"] != 100
    assert "qwen2.5:7b" in result["error"]


def test_pipeline_exception_frees_the_slot(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    _use_fake_redis(monkeypatch)
    monkeypatch.setattr("app.worker.tasks.httpx.get", _ollama(["qwen2.5:7b"]))

    def crash(file_id, file_path, offer_id):
        raise RuntimeError("graf padl")

    monkeypatch.setattr(tasks, "run_analysis_pipeline", crash)
    file_id = _store_pdf()
    result = process_cv.apply(args=[file_id]).get()

    assert result["status"] == "FAILED"
    assert "graf padl" in result["error"]
    assert get_repository().get(file_id).error_message == "graf padl"
    assert state_store.acquire_slot(limit=1) is True

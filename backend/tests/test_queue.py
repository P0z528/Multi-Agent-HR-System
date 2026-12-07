import fakeredis

from app.services import redis_keys, state_store, storage
from app.worker.tasks import process_cv


def test_github_cache_keys_and_ttl():
    assert redis_keys.github_profile_key("octocat") == "github:user:octocat:profile"
    assert redis_keys.github_repos_key("octocat") == "github:user:octocat:repos"
    assert redis_keys.GITHUB_PROFILE_TTL_SECONDS == 3600
    assert redis_keys.GITHUB_REPOS_TTL_SECONDS == 1800


def test_second_model_slot_is_rejected():
    fake = fakeredis.FakeRedis(decode_responses=True)
    original = state_store.client
    state_store.client = lambda: fake
    try:
        assert state_store.acquire_slot(limit=1) is True
        assert state_store.acquire_slot(limit=1) is False
        state_store.release_slot()
        assert state_store.acquire_slot(limit=1) is True
    finally:
        state_store.client = original


def test_process_cv_reports_ready_for_parsing(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    fake = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr(state_store, "client", lambda: fake)

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"models": [{"name": "qwen2.5:7b"}]}

    monkeypatch.setattr("app.worker.tasks.httpx.get", lambda *args, **kwargs: Response())
    record = storage.save_cv("oferta-1", "cv.pdf", b"%PDF-1.4\n")

    result = process_cv.apply(args=[record.file_id]).get()
    progress = state_store.read_progress(record.file_id)

    assert result["step"] == "ready_for_parsing"
    assert result["offer_id"] == "oferta-1"
    assert progress["progress"] == 100
    assert progress["step"] == "ready_for_parsing"

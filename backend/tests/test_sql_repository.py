"""SqlCvRepository, 404 dla nieistniejącej oferty i przepływ logowanie-oferta-upload."""

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.session import get_session_factory
from app.main import app
from app.models.cv_document import CvDocument
from app.services.cv_repository import CvRecord, OfferNotFoundError, SqlCvRepository
from app.services.security import DEMO_EMAIL, DEMO_PASSWORD
from tests.conftest import auth_headers
from tests.test_offers import OFFER


def test_sql_repository_persists_status(monkeypatch):
    monkeypatch.setenv("CV_REPOSITORY", "sql")
    headers = auth_headers()
    with TestClient(app) as client:
        offer_id = client.post("/offers", json=OFFER, headers=headers).json()["id"]

    repository = SqlCvRepository()
    record = repository.add(
        CvRecord(
            file_id="a" * 32,
            offer_id=offer_id,
            original_name="cv.pdf",
            content_type="application/pdf",
            size=12,
        )
    )
    updated = repository.update_status(record.file_id, "DONE", None)
    assert updated.status == "DONE"
    assert repository.get(record.file_id).offer_id == offer_id
    assert [item.file_id for item in repository.list_for_offer(offer_id)] == [record.file_id]
    repository.delete(record.file_id)


def test_missing_offer_raises_not_found(monkeypatch):
    monkeypatch.setenv("CV_REPOSITORY", "sql")
    repository = SqlCvRepository()
    try:
        repository.ensure_offer("b" * 32)
    except OfferNotFoundError as exc:
        assert exc.message == "Nie ma takiej oferty."
    else:
        raise AssertionError("Oczekiwano OfferNotFoundError")


def test_upload_unknown_offer_returns_404(tmp_path, monkeypatch):
    monkeypatch.setenv("CV_REPOSITORY", "sql")
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(
        "app.api.uploads.enqueue_processing",
        lambda file_id: f"task-{file_id[:8]}",
    )
    with TestClient(app) as client:
        response = client.post(
            "/uploads",
            data={"offer_id": "c" * 32},
            files=[("files", ("cv.pdf", b"%PDF-1.4\n", "application/pdf"))],
            headers=auth_headers(),
        )
    assert response.status_code == 404
    assert not (tmp_path / "files").exists()


def test_login_offer_upload_writes_postgres_and_enqueues(tmp_path, monkeypatch):
    monkeypatch.setenv("CV_REPOSITORY", "sql")
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    queued: list[str] = []

    def enqueue(file_id: str) -> str:
        queued.append(file_id)
        return f"task-{file_id[:8]}"

    monkeypatch.setattr("app.api.uploads.enqueue_processing", enqueue)
    with TestClient(app) as client:
        login = client.post(
            "/auth/login",
            json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD},
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        offer = client.post("/offers", json=OFFER, headers=headers)
        offer_id = offer.json()["id"]
        uploaded = client.post(
            "/uploads",
            data={"offer_id": offer_id},
            files=[("files", ("cv.pdf", b"%PDF-1.4\ncv", "application/pdf"))],
            headers=headers,
        )

    assert login.status_code == 200
    assert offer.status_code == 201
    assert uploaded.status_code == 200
    file_id = uploaded.json()["accepted"][0]["file_id"]
    assert queued == [file_id]

    session = get_session_factory()()
    try:
        document = session.scalar(select(CvDocument).where(CvDocument.file_id == file_id))
    finally:
        session.close()
    assert document is not None
    assert document.offer_id == offer_id
    assert document.status == "PENDING"
    assert document.original_name == "cv.pdf"

import io
import zipfile

import redis
from fastapi.testclient import TestClient

from app.api import uploads as uploads_module
from app.main import app
from app.services import state_store, storage
from tests.conftest import auth_headers


def _docx() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", "<w:document/>")
    return buffer.getvalue()


def _default_enqueue(file_id: str) -> str:
    return f"task-{file_id[:8]}"


def _client(tmp_path, monkeypatch, enqueue=None):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(uploads_module, "enqueue_processing", enqueue or _default_enqueue)
    return TestClient(app)


def test_missing_token_is_unauthorized():
    response = TestClient(app).get("/uploads", params={"offer_id": "oferta-1"})
    assert response.status_code == 401


def test_upload_preview_and_download(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    response = client.post(
        "/uploads",
        data={"offer_id": "oferta-1"},
        files=[
            ("files", ("a.pdf", b"%PDF-1.4\nalfa", "application/pdf")),
            ("files", ("b.docx", _docx(), "application/octet-stream")),
        ],
        headers=auth_headers(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["offer_id"] == "oferta-1"
    assert len(body["accepted"]) == 2
    assert body["rejected"] == []
    file_id = body["accepted"][0]["file_id"]

    preview = client.get(f"/uploads/{file_id}/preview", headers=auth_headers())
    download = client.get(f"/uploads/{file_id}", headers=auth_headers())
    listed = client.get("/uploads", params={"offer_id": "oferta-1"}, headers=auth_headers())

    assert preview.status_code == 200
    assert preview.headers["x-content-type-options"] == "nosniff"
    assert "inline" in preview.headers["content-disposition"].lower()
    assert preview.content.startswith(b"%PDF")
    assert "attachment" in download.headers["content-disposition"].lower()
    assert len(listed.json()["items"]) == 2


def test_upload_rejects_unknown_extension(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    response = client.post(
        "/uploads",
        data={"offer_id": "oferta-1"},
        files=[("files", ("notatka.txt", b"tekst", "text/plain"))],
        headers=auth_headers(),
    )
    assert response.status_code == 400


def test_more_than_twenty_files_is_rejected(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    files = [("files", (f"{index}.pdf", b"%PDF-1.4", "application/pdf")) for index in range(21)]
    response = client.post("/uploads", data={"offer_id": "oferta-1"}, files=files, headers=auth_headers())
    assert response.status_code == 400


def test_http_upload_respects_size_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_MAX_BYTES", "8")
    client = _client(tmp_path, monkeypatch)
    response = client.post(
        "/uploads",
        data={"offer_id": "oferta-1"},
        files=[("files", ("cv.pdf", b"%PDF-1.4 too long", "application/pdf"))],
        headers=auth_headers(),
    )
    assert response.status_code == 400
    assert not list((tmp_path / "files").glob("*")) if (tmp_path / "files").exists() else True


def test_zip_pretending_to_be_docx_is_rejected(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("readme.txt", "not a document")
    response = client.post(
        "/uploads",
        data={"offer_id": "oferta-1"},
        files=[("files", ("cv.docx", buffer.getvalue(), "application/octet-stream"))],
        headers=auth_headers(),
    )
    assert response.status_code == 400


def test_mixed_batch_keeps_only_valid_files(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    response = client.post(
        "/uploads",
        data={"offer_id": "oferta-1"},
        files=[
            ("files", ("cv.pdf", b"%PDF-1.4\nok", "application/pdf")),
            ("files", ("notatka.txt", b"zle", "text/plain")),
        ],
        headers=auth_headers(),
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body["accepted"]) == 1
    assert len(body["rejected"]) == 1
    assert len(list((tmp_path / "files").iterdir())) == 1


def test_queue_outage_removes_the_file(tmp_path, monkeypatch):
    def broken(file_id: str) -> str:
        raise RuntimeError("broker down")

    client = _client(tmp_path, monkeypatch, enqueue=broken)
    response = client.post(
        "/uploads",
        data={"offer_id": "oferta-1"},
        files=[("files", ("cv.pdf", b"%PDF-1.4\n", "application/pdf"))],
        headers=auth_headers(),
    )
    assert response.status_code == 503
    assert not (tmp_path / "files").exists() or list((tmp_path / "files").iterdir()) == []
    assert not (tmp_path / "index").exists() or list((tmp_path / "index").iterdir()) == []


def test_progress_missing_file_and_redis_outage(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    missing = client.get(f"/uploads/{'ab' * 16}/progress", headers=auth_headers())
    assert missing.status_code == 404

    created = client.post(
        "/uploads",
        data={"offer_id": "oferta-1"},
        files=[("files", ("cv.pdf", b"%PDF-1.4\n", "application/pdf"))],
        headers=auth_headers(),
    )
    file_id = created.json()["accepted"][0]["file_id"]

    def explode(file_id: str):
        raise redis.RedisError("down")

    monkeypatch.setattr(state_store, "read_progress", explode)
    failed = client.get(f"/uploads/{file_id}/progress", headers=auth_headers())
    assert failed.status_code == 503


def test_offer_progress_counts_pending_files(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    client.post(
        "/uploads",
        data={"offer_id": "oferta-1"},
        files=[("files", ("cv.pdf", b"%PDF-1.4\n", "application/pdf"))],
        headers=auth_headers(),
    )
    progress = client.get("/uploads/progress", params={"offer_id": "oferta-1"}, headers=auth_headers())
    body = progress.json()
    assert progress.status_code == 200
    assert body["total"] == 1
    assert body["pending"] == 1
    assert body["items"][0]["status"] == "PENDING"
    assert storage.cv_path(body["items"][0]["file_id"]).is_file()

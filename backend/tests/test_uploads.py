from fastapi.testclient import TestClient

from app.api import uploads as uploads_module
from app.main import app
from app.services import storage


def test_upload_preview_and_download(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(uploads_module, "enqueue_processing", lambda file_id: f"task-{file_id[:8]}")
    client = TestClient(app)

    response = client.post(
        "/uploads",
        data={"offer_id": "oferta-1"},
        files=[
            ("files", ("a.pdf", b"%PDF-1.4\nalfa", "application/pdf")),
            ("files", ("b.docx", b"PK\x03\x04beta", "application/octet-stream")),
        ],
    )

    assert response.status_code == 200
    body = response.json()
    assert body["offer_id"] == "oferta-1"
    assert len(body["items"]) == 2
    file_id = body["items"][0]["file_id"]

    preview = client.get(f"/uploads/{file_id}/preview")
    download = client.get(f"/uploads/{file_id}")
    listed = client.get("/uploads", params={"offer_id": "oferta-1"})

    assert preview.status_code == 200
    assert "inline" in preview.headers["content-disposition"].lower()
    assert preview.content.startswith(b"%PDF")
    assert "attachment" in download.headers["content-disposition"].lower()
    assert len(listed.json()["items"]) == 2
    assert storage.get_cv(file_id).offer_id == "oferta-1"


def test_upload_rejects_unknown_extension(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    client = TestClient(app)

    response = client.post(
        "/uploads",
        data={"offer_id": "oferta-1"},
        files=[("files", ("notatka.txt", b"tekst", "text/plain"))],
    )

    assert response.status_code == 400

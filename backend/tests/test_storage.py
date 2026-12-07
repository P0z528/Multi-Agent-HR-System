import io
import zipfile

import pytest

from app.services import storage
from app.services.cv_repository import CvRecord, JsonCvRepository, RepositoryError


def _docx(*names: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name in names:
            archive.writestr(name, "<xml/>")
    return buffer.getvalue()


def test_save_pdf_keeps_windows_basename(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    record = storage.save_bytes(r"..\..\secret\cv.pdf", b"%PDF-1.4\nJan")

    assert record.original_name == "cv.pdf"
    assert storage.cv_path(record.file_id).read_bytes().startswith(b"%PDF")
    storage.delete_cv(record.file_id)
    with pytest.raises(storage.StorageError):
        storage.cv_path(record.file_id)


def test_repository_lists_only_one_offer(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    stored = storage.save_bytes("cv.pdf", b"%PDF-1.4\nJan")
    repo = JsonCvRepository()
    repo.add(
        CvRecord(
            file_id=stored.file_id,
            offer_id="oferta-1",
            original_name=stored.original_name,
            content_type=stored.content_type,
            size=stored.size,
        )
    )

    assert [item.file_id for item in repo.list_for_offer("oferta-1")] == [stored.file_id]
    with pytest.raises(RepositoryError):
        repo.add(
            CvRecord(
                file_id="a" * 32,
                offer_id="../oferta",
                original_name="cv.pdf",
                content_type="application/pdf",
                size=1,
            )
        )


def test_save_rejects_other_types_and_fake_docx(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))

    with pytest.raises(storage.StorageError):
        storage.save_bytes("cv.exe", b"MZ")
    with pytest.raises(storage.StorageError):
        storage.save_bytes("notatka.txt", b"tekst")
    with pytest.raises(storage.StorageError):
        storage.save_bytes("cv.docx", b"PK\x03\x04not-a-zip")
    with pytest.raises(storage.StorageError):
        storage.save_bytes("cv.docx", _docx("readme.txt"))


def test_real_docx_is_accepted(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    record = storage.save_bytes("cv.docx", _docx("word/document.xml"))
    assert record.content_type.endswith("wordprocessingml.document")


def test_save_rejects_oversize_file(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("UPLOAD_MAX_BYTES", "8")

    with pytest.raises(storage.StorageError):
        storage.save_bytes("cv.pdf", b"%PDF-1.4 too long")

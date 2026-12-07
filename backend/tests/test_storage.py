import pytest

from app.services import storage


def test_save_pdf_is_listed_for_the_offer(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    record = storage.save_cv("oferta-1", "cv.pdf", b"%PDF-1.4\nJan")

    assert record.offer_id == "oferta-1"
    assert record.original_name == "cv.pdf"
    assert storage.cv_path(record.file_id).read_bytes().startswith(b"%PDF")
    assert [item.file_id for item in storage.list_for_offer("oferta-1")] == [record.file_id]


def test_save_rejects_other_types_and_paths(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))

    with pytest.raises(storage.StorageError):
        storage.save_cv("oferta-1", "cv.exe", b"MZ")
    with pytest.raises(storage.StorageError):
        storage.save_cv("../oferta", "cv.pdf", b"%PDF-1.4")
    with pytest.raises(storage.StorageError):
        storage.save_cv("oferta-1", "../../etc/passwd.pdf", b"not a pdf")


def test_save_rejects_oversize_file(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("UPLOAD_MAX_BYTES", "8")

    with pytest.raises(storage.StorageError):
        storage.save_cv("oferta-1", "cv.pdf", b"%PDF-1.4 too long")

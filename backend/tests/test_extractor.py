from __future__ import annotations

import io
import logging
import zipfile
from pathlib import Path

import docx
import pymupdf
import pytest

from app.services import storage
from app.services.extractor import ExtractionError, extract_text_from_file

EXAMPLE_DIR = Path(__file__).resolve().parent.parent / "examplepdf"

VALID_PDF_EXPECTATIONS = {
    "01_senior_python_pl.pdf": ("Jan Kowalski", "https://github.com/octocat"),
    "02_mid_fullstack_en.pdf": ("Anna Nowak", "https://github.com/gaearon"),
    "03_junior_backend_no_github_pl.pdf": ("Piotr Wiśniewski", "Politechnika Gdańska"),
    "04_devops_nonexistent_github_en.pdf": (
        "Elena Kowalczyk",
        "nonexistent-hr-test-user-999999",
    ),
    "05_data_engineer_multipage_pl.pdf": ("Tomasz Zieliński", "Strona 2"),
    "06_non_it_mismatch_pl.pdf": ("Katarzyna Wójcik", "Kadr i Płac"),
    "15_lead_architect_repo_url_en.pdf": ("Dawid Kaczmarek", "https://github.com/torvalds/linux"),
    "16_mobile_android_kotlin_pl.pdf": ("Natalia Piotrowska", "https://github.com/JakeWharton"),
}

VALID_DOCX_EXPECTATIONS = {
    "07_backend_python_pl.docx": ("Michał Lewandowski", "SQLAlchemy"),
    "08_frontend_react_en.docx": ("Sara Kamińska", "TanStack Table"),
    "09_qa_no_github_pl.docx": ("Bartosz Szymański", "11 500 PLN"),
    "10_minimal_sparse_en.docx": ("Alex Mazur", "Python, SQL, Git"),
    "17_career_switcher_bootcamp_pl.docx": ("Karolina Dąbrowska", "7000-9000 PLN"),
    "18_overqualified_cto_en.docx": ("Adam Król", "45000 PLN"),
}


@pytest.mark.parametrize(("filename", "expected_snippets"), VALID_PDF_EXPECTATIONS.items())
def test_extracts_valid_pdfs(filename: str, expected_snippets: tuple[str, str]) -> None:
    text = extract_text_from_file(EXAMPLE_DIR / filename)

    for snippet in expected_snippets:
        assert snippet in text


@pytest.mark.parametrize(("filename", "expected_snippets"), VALID_DOCX_EXPECTATIONS.items())
def test_extracts_valid_docxs_including_tables(
    filename: str,
    expected_snippets: tuple[str, str],
) -> None:
    text = extract_text_from_file(EXAMPLE_DIR / filename)

    for snippet in expected_snippets:
        assert snippet in text


def test_extracts_extensionless_stored_pdf_and_docx(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))

    pdf_bytes = (EXAMPLE_DIR / "01_senior_python_pl.pdf").read_bytes()
    docx_bytes = (EXAMPLE_DIR / "07_backend_python_pl.docx").read_bytes()

    stored_pdf = storage.save_bytes("cv.pdf", pdf_bytes)
    stored_docx = storage.save_bytes("cv.docx", docx_bytes)

    pdf_path = storage.cv_path(stored_pdf.file_id)
    docx_path = storage.cv_path(stored_docx.file_id)
    assert pdf_path.suffix == ""
    assert docx_path.suffix == ""

    assert "Jan Kowalski" in extract_text_from_file(pdf_path)
    assert "Michał Lewandowski" in extract_text_from_file(docx_path)


def test_rejects_scanned_pdf_without_text_layer() -> None:
    with pytest.raises(ExtractionError, match="warstwy tekstowej"):
        extract_text_from_file(EXAMPLE_DIR / "11_scanned_no_text_layer.pdf")


def test_rejects_corrupted_truncated_pdf() -> None:
    with pytest.raises(ExtractionError):
        extract_text_from_file(EXAMPLE_DIR / "12_corrupted_truncated.pdf")


def test_rejects_corrupted_docx_archive() -> None:
    with pytest.raises(ExtractionError):
        extract_text_from_file(EXAMPLE_DIR / "13_corrupted_archive.docx")


def test_rejects_empty_zero_byte_file() -> None:
    with pytest.raises(ExtractionError, match="pusty"):
        extract_text_from_file(EXAMPLE_DIR / "14_empty_zero_bytes.pdf")


def test_rejects_password_protected_pdf(tmp_path: Path) -> None:
    encrypted_path = tmp_path / "protected.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Poufne CV")
    doc.save(
        encrypted_path,
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        user_pw="secret-user",
        owner_pw="secret-owner",
    )
    doc.close()

    with pytest.raises(ExtractionError, match="hasłem"):
        extract_text_from_file(encrypted_path)


def test_rejects_fake_pdf_extension(tmp_path: Path) -> None:
    fake_pdf = tmp_path / "not_a_pdf.pdf"
    fake_pdf.write_text("To zwykły plik tekstowy udający PDF", encoding="utf-8")

    with pytest.raises(ExtractionError, match="nagłówek"):
        extract_text_from_file(fake_pdf)


def test_rejects_zip_without_word_document_xml(tmp_path: Path) -> None:
    fake_docx = tmp_path / "fake.docx"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("readme.txt", "not a docx")
    fake_docx.write_bytes(buf.getvalue())

    with pytest.raises(ExtractionError, match="DOCX"):
        extract_text_from_file(fake_docx)


def test_rejects_empty_docx_document(tmp_path: Path) -> None:
    empty_docx = tmp_path / "empty.docx"
    document = docx.Document()
    document.save(str(empty_docx))

    with pytest.raises(ExtractionError, match="treści tekstowej"):
        extract_text_from_file(empty_docx)


def test_rejects_missing_file_and_unsupported_extension(tmp_path: Path) -> None:
    with pytest.raises(ExtractionError, match="Nie znaleziono"):
        extract_text_from_file(tmp_path / "missing.pdf")

    txt_file = tmp_path / "cv.txt"
    txt_file.write_text("Jan Kowalski", encoding="utf-8")
    with pytest.raises(ExtractionError, match="Nieobsługiwany format"):
        extract_text_from_file(txt_file)


def test_logs_contain_no_pii_or_cv_content(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG, logger="app.services.extractor"):
        extract_text_from_file(EXAMPLE_DIR / "01_senior_python_pl.pdf")

    joined_logs = "\n".join(record.getMessage() for record in caplog.records)
    assert "Jan Kowalski" not in joined_logs
    assert "jan.kowalski@example.com" not in joined_logs
    assert "01_senior_python_pl.pdf" not in joined_logs
    assert "format=pdf" in joined_logs

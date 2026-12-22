from __future__ import annotations

import logging
import re
import zipfile
from pathlib import Path
from typing import Literal

import docx
import pymupdf
from docx.document import Document as DocxDocument
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = frozenset({".pdf", ".docx"})
PDF_SIGNATURE = b"%PDF"
ZIP_SIGNATURE = b"PK"
MIN_TEXT_CHARS_WITH_IMAGES = 20

_MULTI_BLANK_LINES_RE = re.compile(r"\n{3,}")
_WHITESPACE_RE = re.compile(r"\s+")


class ExtractionError(ValueError):
    pass


def extract_text_from_file(file_path: Path | str) -> str:
    path = Path(file_path)
    file_format = _detect_format(path)

    if file_format == "pdf":
        text = _extract_pdf_text(path)
    else:
        text = _extract_docx_text(path)

    logger.info(
        "Ekstrakcja CV zakończona pomyślnie: format=%s, chars=%d.",
        file_format,
        len(text),
    )
    return text


def _detect_format(path: Path) -> Literal["pdf", "docx"]:
    if not path.exists() or not path.is_file():
        raise ExtractionError("Nie znaleziono pliku CV do odczytu.")

    try:
        size = path.stat().st_size
    except OSError as exc:
        raise ExtractionError("Nie udało się odczytać metadanych pliku CV.") from exc

    if size == 0:
        raise ExtractionError("Plik CV jest pusty (0 bajtów).")

    suffix = path.suffix.lower()
    if suffix and suffix not in SUPPORTED_EXTENSIONS:
        raise ExtractionError(
            "Nieobsługiwany format pliku CV. Dozwolone są wyłącznie pliki PDF i DOCX."
        )

    try:
        with path.open("rb") as handle:
            header = handle.read(8)
    except OSError as exc:
        raise ExtractionError("Nie udało się odczytać nagłówka pliku CV.") from exc

    if suffix == ".pdf":
        if not header.startswith(PDF_SIGNATURE):
            raise ExtractionError("Plik PDF jest uszkodzony lub ma nieprawidłowy nagłówek.")
        return "pdf"

    if suffix == ".docx":
        if not _is_valid_docx_archive(path, header):
            raise ExtractionError(
                "Plik DOCX jest uszkodzony lub nie jest poprawnym dokumentem Word."
            )
        return "docx"

    if header.startswith(PDF_SIGNATURE):
        return "pdf"
    if _is_valid_docx_archive(path, header):
        return "docx"

    raise ExtractionError(
        "Nie udało się rozpoznać formatu pliku CV. Dozwolone są wyłącznie poprawne pliki PDF i DOCX."
    )


def _is_valid_docx_archive(path: Path, header: bytes) -> bool:
    if not header.startswith(ZIP_SIGNATURE):
        return False
    try:
        with zipfile.ZipFile(path) as archive:
            return "word/document.xml" in archive.namelist()
    except (zipfile.BadZipFile, OSError):
        return False


def _extract_pdf_text(path: Path) -> str:
    try:
        doc = pymupdf.open(path)
    except Exception as exc:
        raise ExtractionError(
            "Nie udało się otworzyć pliku PDF — plik może być uszkodzony."
        ) from exc

    try:
        if doc.needs_pass:
            raise ExtractionError(
                "Plik PDF jest zabezpieczony hasłem i nie może zostać odczytany."
            )

        if doc.page_count == 0:
            raise ExtractionError("Plik PDF nie zawiera żadnych stron.")

        pages_text: list[str] = []
        has_raster_images = False

        try:
            for page in doc:
                page_text = page.get_text("text") or ""
                if page_text.strip():
                    pages_text.append(page_text)
                if not has_raster_images and page.get_images(full=False):
                    has_raster_images = True
        except Exception as exc:
            raise ExtractionError(
                "Nie udało się odczytać treści pliku PDF — plik może być uszkodzony."
            ) from exc

        normalized = _normalize_text(pages_text)
        non_ws_len = len(_WHITESPACE_RE.sub("", normalized))

        if non_ws_len == 0 or (has_raster_images and non_ws_len < MIN_TEXT_CHARS_WITH_IMAGES):
            if has_raster_images:
                raise ExtractionError(
                    "Plik PDF nie zawiera warstwy tekstowej (wykryto skan lub obraz). "
                    "Obsługa OCR nie jest wspierana."
                )
            raise ExtractionError("Plik PDF nie zawiera żadnej treści tekstowej.")

        return normalized
    finally:
        doc.close()


def _extract_docx_text(path: Path) -> str:
    try:
        document: DocxDocument = docx.Document(str(path))
    except Exception as exc:
        raise ExtractionError(
            "Nie udało się otworzyć pliku DOCX — plik może być uszkodzony."
        ) from exc

    chunks: list[str] = []
    body = document.element.body
    for child in body.iterchildren():
        if isinstance(child, CT_P):
            paragraph_text = Paragraph(child, document).text.strip()
            if paragraph_text:
                chunks.append(paragraph_text)
        elif isinstance(child, CT_Tbl):
            table_lines = _extract_table_lines(Table(child, document))
            chunks.extend(table_lines)

    normalized = _normalize_text(chunks)
    if not normalized:
        raise ExtractionError("Plik DOCX nie zawiera żadnej treści tekstowej.")
    return normalized


def _extract_table_lines(table: Table) -> list[str]:
    lines: list[str] = []
    for row in table.rows:
        seen_cells: set[int] = set()
        cell_values: list[str] = []
        for cell in row.cells:
            tc_id = id(cell._tc)
            if tc_id in seen_cells:
                continue
            seen_cells.add(tc_id)
            cleaned = " ".join(part.strip() for part in cell.text.splitlines() if part.strip())
            if cleaned:
                cell_values.append(cleaned)
        if cell_values:
            lines.append(" | ".join(cell_values))
    return lines


def _normalize_text(chunks: list[str]) -> str:
    if not chunks:
        return ""
    joined = "\n".join(chunks).replace("\r\n", "\n").replace("\r", "\n")
    cleaned_lines = [line.rstrip() for line in joined.splitlines()]
    collapsed = _MULTI_BLANK_LINES_RE.sub("\n\n", "\n".join(cleaned_lines))
    return collapsed.strip()

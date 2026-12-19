"""Extract plain text from uploaded documents."""

import csv
import io
from collections.abc import Callable
from pathlib import Path

import docx
import openpyxl
import pptx
from pypdf import PdfReader

IMAGE_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


class UnsupportedFileError(ValueError):
    pass


class EmptyDocumentError(ValueError):
    pass


def _pdf(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n\n".join(f"[Page {i}]\n{text}" for i, text in enumerate(pages, 1) if text.strip())


def _docx(data: bytes) -> str:
    document = docx.Document(io.BytesIO(data))
    parts = [p.text for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text.strip() for cell in row.cells))
    return "\n".join(parts)


def _xlsx(data: bytes) -> str:
    workbook = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    parts = []
    for sheet in workbook.worksheets:
        rows = [
            " | ".join("" if v is None else str(v) for v in row)
            for row in sheet.iter_rows(values_only=True)
            if any(v is not None for v in row)
        ]
        if rows:
            parts.append(f"[Sheet: {sheet.title}]\n" + "\n".join(rows))
    workbook.close()
    return "\n\n".join(parts)


def _pptx(data: bytes) -> str:
    presentation = pptx.Presentation(io.BytesIO(data))
    parts = []
    for i, slide in enumerate(presentation.slides, 1):
        texts = [
            shape.text_frame.text for shape in slide.shapes if shape.has_text_frame and shape.text_frame.text.strip()
        ]
        if texts:
            parts.append(f"[Slide {i}]\n" + "\n".join(texts))
    return "\n\n".join(parts)


def _csv(data: bytes) -> str:
    rows = csv.reader(io.StringIO(_decode(data)))
    return "\n".join(" | ".join(row) for row in rows)


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UnsupportedFileError("Could not read the file's text encoding.")


EXTRACTORS: dict[str, Callable[[bytes], str]] = {
    ".pdf": _pdf,
    ".docx": _docx,
    ".xlsx": _xlsx,
    ".pptx": _pptx,
    ".csv": _csv,
    ".txt": _decode,
    ".md": _decode,
    ".json": _decode,
}

SUPPORTED_EXTENSIONS = sorted([*EXTRACTORS, *IMAGE_TYPES])


def file_extension(filename: str | None) -> str:
    return Path(filename or "").suffix.lower()


def extract_text(filename: str | None, data: bytes) -> str:
    """Return the document's text. Raises UnsupportedFileError or EmptyDocumentError."""
    extractor = EXTRACTORS.get(file_extension(filename))
    if extractor is None:
        raise UnsupportedFileError(f"Unsupported file type. Allowed: {', '.join(SUPPORTED_EXTENSIONS)}.")
    try:
        text = extractor(data)
    except UnsupportedFileError:
        raise
    except Exception as exc:  # corrupt or mislabelled file
        raise UnsupportedFileError("The file could not be read. It may be damaged or not match its extension.") from exc
    if not text.strip():
        raise EmptyDocumentError(
            "No readable text found in the document (scanned PDFs and images of text are not supported)."
        )
    return text

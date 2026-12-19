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

import io

import docx
import openpyxl
import pptx
import pytest

from app.services.documents import EmptyDocumentError, UnsupportedFileError, extract_text


def _minimal_pdf(text: str) -> bytes:
    """Build a one-page PDF containing `text` (no extra libraries needed)."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>"
        ),
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = io.BytesIO(), []
    out.write(b"%PDF-1.4\n")
    for i, obj in enumerate(objects, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % i + obj + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for off in offsets:
        out.write(b"%010d 00000 n \n" % off)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref))
    return out.getvalue()


def _save(obj) -> bytes:
    buffer = io.BytesIO()
    obj.save(buffer)
    return buffer.getvalue()


def test_pdf() -> None:
    assert "Hello PDF" in extract_text("a.pdf", _minimal_pdf("Hello PDF"))


def test_docx() -> None:
    document = docx.Document()
    document.add_paragraph("Hello Word")
    assert "Hello Word" in extract_text("a.docx", _save(document))


def test_xlsx() -> None:
    workbook = openpyxl.Workbook()
    workbook.active.append(["name", "score"])
    workbook.active.append(["Ana", 9])
    text = extract_text("a.xlsx", _save(workbook))
    assert "name | score" in text and "Ana | 9" in text


def test_pptx() -> None:
    presentation = pptx.Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[1])
    slide.shapes.title.text = "Hello Slides"
    assert "Hello Slides" in extract_text("a.pptx", _save(presentation))


def test_csv() -> None:
    assert extract_text("a.csv", b"a,b\n1,2\n") == "a | b\n1 | 2"


def test_unsupported_extension() -> None:
    with pytest.raises(UnsupportedFileError):
        extract_text("a.doc", b"old word file")


def test_empty_document() -> None:
    with pytest.raises(EmptyDocumentError):
        extract_text("a.txt", b"")

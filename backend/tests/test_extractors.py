import io

import pytest
from docx import Document
from pypdf import PdfWriter

from src.resources.errors import ExtractionError
from src.resources.extractors import (
    MAX_CHARS,
    TRUNCATION_MARKER,
    ExtractedSource,
    docx_extractor,
    pdf_extractor,
    text_extractor,
    truncate,
)


def build_pdf(page_texts: list[str]) -> bytes:
    """Build a minimal PDF with one text line per page (empty string gives a blank page)."""
    objects: list[bytes] = []
    n_pages = len(page_texts)
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(n_pages))
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {n_pages} >>".encode())
    font_id = 3 + 2 * n_pages
    for i, text in enumerate(page_texts):
        content_id = 4 + 2 * i
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {content_id} 0 R "
                f"/Resources << /Font << /F1 {font_id} 0 R >> >> >>"
            ).encode()
        )
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode() if text else b""
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_at = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode() + b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n".encode()
    return bytes(out)


def build_docx(paragraphs: list[str], table_cells: list[list[str]] | None = None) -> bytes:
    document = Document()
    for paragraph in paragraphs:
        document.add_paragraph(paragraph)
    if table_cells:
        table = document.add_table(rows=len(table_cells), cols=len(table_cells[0]))
        for r, row in enumerate(table_cells):
            for c, value in enumerate(row):
                table.cell(r, c).text = value
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_truncate_helper_short_text_unchanged():
    assert truncate("hello") == "hello"


def test_truncate_helper_long_text_gets_marker():
    result = truncate("a" * (MAX_CHARS + 500))
    assert result == "a" * MAX_CHARS + TRUNCATION_MARKER


async def test_text_is_trimmed():
    result = await text_extractor.extract("  \n hello world \n ")
    assert isinstance(result, ExtractedSource)
    assert result.text == "hello world"
    assert result.source_type == "text"


@pytest.mark.parametrize("value", ["", "   ", "\n\t "])
async def test_empty_text_raises(value):
    with pytest.raises(ExtractionError):
        await text_extractor.extract(value)


async def test_long_text_is_truncated():
    result = await text_extractor.extract("x" * (MAX_CHARS * 2))
    assert len(result.text) <= MAX_CHARS + len(TRUNCATION_MARKER)
    assert result.text.endswith(TRUNCATION_MARKER)


async def test_pdf_two_pages_have_markers():
    result = await pdf_extractor.extract(build_pdf(["First page text", "Second page text"]), "notes.pdf")
    assert "[Page 1]" in result.text
    assert "[Page 2]" in result.text
    assert "First page text" in result.text
    assert "Second page text" in result.text
    assert result.label == "notes.pdf"
    assert result.source_type == "pdf"


async def test_pdf_without_text_raises():
    with pytest.raises(ExtractionError):
        await pdf_extractor.extract(build_pdf(["", ""]), "scan.pdf")


async def test_pdf_blank_page_from_writer_raises():
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buffer = io.BytesIO()
    writer.write(buffer)
    with pytest.raises(ExtractionError):
        await pdf_extractor.extract(buffer.getvalue(), "blank.pdf")


async def test_pdf_encrypted_raises():
    writer = PdfWriter(clone_from=io.BytesIO(build_pdf(["secret"])))
    writer.encrypt("pw")
    buffer = io.BytesIO()
    writer.write(buffer)
    with pytest.raises(ExtractionError, match="password"):
        await pdf_extractor.extract(buffer.getvalue(), "locked.pdf")


@pytest.mark.parametrize("data", [b"", b"not a pdf at all", b"%PDF-1.4\ngarbage"])
async def test_pdf_corrupt_raises_extraction_error(data):
    with pytest.raises(ExtractionError):
        await pdf_extractor.extract(data, "bad.pdf")


async def test_pdf_long_text_is_truncated():
    result = await pdf_extractor.extract(build_pdf(["word " * 200] * 80), "long.pdf")
    assert len(result.text) <= MAX_CHARS + len(TRUNCATION_MARKER)
    assert result.text.endswith(TRUNCATION_MARKER)


async def test_docx_paragraphs_and_tables_extracted():
    data = build_docx(["Intro paragraph", "", "Second paragraph"], [["Cell A", "Cell B"]])
    result = await docx_extractor.extract(data, "brief.docx")
    assert "Intro paragraph" in result.text
    assert "Second paragraph" in result.text
    assert "Cell A" in result.text
    assert "Cell B" in result.text
    assert result.label == "brief.docx"
    assert result.source_type == "docx"


async def test_docx_without_text_raises():
    with pytest.raises(ExtractionError):
        await docx_extractor.extract(build_docx([]), "empty.docx")


@pytest.mark.parametrize("data", [b"", b"not a docx", b"PK\x03\x04broken"])
async def test_docx_corrupt_raises_extraction_error(data):
    with pytest.raises(ExtractionError):
        await docx_extractor.extract(data, "bad.docx")


async def test_docx_long_text_is_truncated():
    result = await docx_extractor.extract(build_docx(["word " * 100] * 200), "long.docx")
    assert len(result.text) <= MAX_CHARS + len(TRUNCATION_MARKER)
    assert result.text.endswith(TRUNCATION_MARKER)
